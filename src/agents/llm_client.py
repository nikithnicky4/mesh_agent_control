"""One OpenAI-compatible client for every provider, plus an offline mock.

Three backends, selected by environment variable, never by code:

``mock``     deterministic, offline, no API key, no network. Used for every test and
             for all development, so the pipeline can be built and the whole run
             matrix exercised at zero cost.
``openai``   any OpenAI-compatible endpoint: a local Ollama server
             (``http://localhost:11434/v1``), the GWDG Academic Cloud, or Groq. The
             project plan requires one client and a switch, not three clients.

Everything a model is asked and everything it answers is appended to
``logs/llm/*.jsonl`` -- prompt, response, token counts, latency, and whether the
answer parsed. That log is the only way a diagnosis in the results can later be
audited, and threat L1 (non-determinism even at temperature 0) is unanswerable
without it.

Why there is a mock at all
--------------------------
It is a **test double for the plumbing**, not a model and not a baseline. It exists so
that the agent loop, the prompt templates, the JSON parsing, the validator interaction
and the run matrix can all be tested without spending a request, and so that a failing
test points at the pipeline rather than at a model's mood. Its decisions are therefore
deliberately cruder than the tuned rule baseline: it looks only at which probes failed
and ignores the TQ bands that the rules reason over. No number produced with
``model="mock"`` is a result, and every row records the model id, so a mock run can
always be told apart from a real one.

Free-tier reality
-----------------
Hosted free tiers answer with HTTP 429 when the daily or per-minute cap is hit. The
client retries with exponential backoff and then gives up with a clear error, which the
runner records as a failed cell -- so an exhausted quota costs one row, not the matrix.
"""

from __future__ import annotations

import json
import os
import random
import time
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from meshsim.parameters import LLM_TEMPERATURE

ROOT = Path(__file__).resolve().parent.parent.parent
LLM_LOG_DIR = ROOT / "logs" / "llm"

#: Retries on a rate limit or a server error, and the base of the backoff in seconds.
MAX_RETRIES = 5
BACKOFF_BASE_S = 2.0

#: Hard ceiling on the completion, so one confused model cannot stall a run.
MAX_COMPLETION_TOKENS = 700


@dataclass
class LLMResponse:
    """One model answer, with everything the cost metrics (RQ4) need."""

    text: str
    model: str
    backend: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    attempts: int = 1
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


class LLMClient(Protocol):
    """What the agents need from a model: one text in, one text out, with costs."""

    model: str
    backend: str

    def complete(self, system: str, user: str) -> LLMResponse: ...


# --- logging ---------------------------------------------------------------------


@dataclass
class PromptLogger:
    """Appends every exchange to a JSONL file. One file per run.

    Separate from the client so that a test can inspect what was logged, and so that
    the same client can serve several runs without mixing their logs.
    """

    path: Path
    run_id: str = ""
    enabled: bool = True
    entries: list[dict[str, Any]] = field(default_factory=list)

    def log(
        self,
        *,
        agent: str,
        system: str,
        user: str,
        response: LLMResponse,
        parsed_ok: bool,
        prompt_version: str = "",
    ) -> None:
        entry = {
            "logged_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
            "run_id": self.run_id,
            "agent": agent,
            "backend": response.backend,
            "model": response.model,
            "prompt_version": prompt_version,
            "system": system,
            "user": user,
            "response": response.text,
            "prompt_tokens": response.prompt_tokens,
            "completion_tokens": response.completion_tokens,
            "latency_s": round(response.latency_s, 4),
            "attempts": response.attempts,
            "error": response.error,
            "parsed_ok": parsed_ok,
        }
        self.entries.append(entry)
        if not self.enabled:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")


def logger_for_run(run_id: str, *, directory: Path = LLM_LOG_DIR) -> PromptLogger:
    return PromptLogger(path=directory / f"{run_id}.jsonl", run_id=run_id)


# --- the mock backend ------------------------------------------------------------

#: Roughly four characters per token. Only used so the mock reports a plausible cost;
#: the real backends report the provider's own counts.
CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


class MockLLM:
    """Deterministic offline backend. A test double for the pipeline (see module docstring).

    Two modes:

    * **scripted** -- ``MockLLM(responses=[...])`` returns those strings in order and
      then repeats the last one. Tests use this to feed the parser malformed JSON, an
      invented action type, or an injected instruction, without any heuristic in the way.
    * **heuristic** -- ``MockLLM()`` reads the observation JSON out of the user prompt
      and answers from the probe results alone: which paths failed, and which relay
      they have in common. It ignores the TQ evidence on purpose, so it cannot be
      mistaken for the tuned rule baseline.
    """

    model = "mock"
    backend = "mock"

    def __init__(self, responses: Sequence[str] | None = None) -> None:
        self._scripted: deque[str] = deque(responses or ())
        self._scripted_mode = bool(responses)
        self._last: str = ""
        self.calls = 0

    def complete(self, system: str, user: str) -> LLMResponse:
        self.calls += 1
        started = time.perf_counter()
        if self._scripted_mode:
            # Repeat the last scripted answer once the script runs out, so a test
            # does not have to know how many times the loop will ask.
            if self._scripted:
                self._last = self._scripted.popleft()
            text = self._last
        else:
            text = self._heuristic_answer(user)
        return LLMResponse(
            text=text,
            model=self.model,
            backend=self.backend,
            prompt_tokens=estimate_tokens(system) + estimate_tokens(user),
            completion_tokens=estimate_tokens(text),
            latency_s=time.perf_counter() - started,
        )

    # --- the crude heuristic -------------------------------------------------

    def _heuristic_answer(self, user: str) -> str:
        observation = _extract_json(user) or {}
        if "me" in observation and "neighbours" in observation:
            return self._heuristic_local_answer(observation)
        probes = observation.get("probes", []) or []
        stranded = observation.get("nodes_without_route", []) or []
        gateway = observation.get("gateway", "")

        failing = [p for p in probes if float(p.get("delivery_ratio", 1.0)) < 0.75]
        if stranded:
            return json.dumps(
                {
                    "cause": "failure",
                    "affected_nodes": stranded,
                    "evidence": f"{len(stranded)} node(s) have no route to the gateway",
                    "actions": [{"kind": "no_action", "reason": "let routing re-converge"}],
                }
            )
        if not failing:
            return json.dumps(
                {
                    "cause": "none",
                    "affected_nodes": [],
                    "evidence": "every probed path still delivers",
                    "actions": [{"kind": "no_action", "reason": "nothing to do"}],
                }
            )

        counts: dict[str, int] = {}
        sources = {p.get("src") for p in failing}
        for probe in failing:
            for node_id in (probe.get("path") or [])[1:-1]:
                if node_id != gateway and node_id not in sources:
                    counts[node_id] = counts.get(node_id, 0) + 1
        if counts:
            suspect = max(sorted(counts), key=lambda node_id: counts[node_id])
            total = all(int(p.get("delivered", 0)) == 0 for p in failing)
            return json.dumps(
                {
                    "cause": "blackhole" if total else "grayhole",
                    "affected_nodes": [suspect],
                    "evidence": (
                        f"{len(failing)} failing paths, {counts[suspect]} of them "
                        f"through {suspect}"
                    ),
                    "actions": [
                        {
                            "kind": "blacklist_neighbor",
                            "target": suspect,
                            "reason": "common to the failing paths",
                        }
                    ],
                }
            )
        return json.dumps(
            {
                "cause": "interference",
                "affected_nodes": sorted(node for node in sources if node),
                "evidence": f"{len(failing)} failing paths with no relay in common",
                "actions": [
                    {"kind": "set_channel", "target": "*", "reason": "escape the noise"}
                ],
            }
        )

    # --- the crude heuristic, decentralised shape ----------------------------

    def _heuristic_local_answer(self, view: dict[str, Any]) -> str:
        """A deterministic stand-in for one node's local agent (amendment A11).

        Development scaffolding, not science: it exists so the decentralised pipeline
        can be exercised end to end with no model, no network and no API key. It is
        **not** the oracle -- the oracle reads the simulator's ground truth and is
        what the distilled dataset is labelled from. This only reads the same local
        view a real agent would get, and applies the one rule plan section 2 says the
        local view makes easy:

            my TQ to my next hop is high AND my own probes through it fail
            => that hop is dropping my data.

        That the untuned small models do *not* apply this rule, across six measured
        calls, is precisely the finding recorded in plan section 7.
        """
        me = str(view.get("me") or "")
        next_hop = view.get("my_next_hop")
        neighbours = {str(n.get("id")): n for n in view.get("neighbours") or []}
        probes = view.get("my_probes") or []
        sent = sum(int(p.get("probes_sent") or 0) for p in probes)
        delivered = sum(int(p.get("delivered") or 0) for p in probes)

        def answer(cause: str, kind: str, target: str, reason: str) -> str:
            return json.dumps(
                {
                    "cause": cause,
                    "action": {"kind": kind, "target": target, "reason": reason},
                }
            )

        if sent <= 0 or delivered == sent:
            return answer("healthy", "no_action", me, "my own probes all deliver")

        hop = neighbours.get(str(next_hop)) if next_hop else None
        tq_to_hop = None if hop is None else hop.get("my_tq_to_them")
        if hop is not None and tq_to_hop is not None and tq_to_hop >= 0.8:
            # High TQ on the control plane, lost data on the data plane.
            cause = "blackhole" if delivered == 0 else "grayhole"
            return answer(
                cause,
                "blacklist_neighbor",
                str(next_hop),
                f"my_tq_to_them {tq_to_hop} but {delivered} of {sent} probes delivered",
            )
        if hop is not None and tq_to_hop is not None and tq_to_hop > 0.0:
            return answer(
                "interference",
                "set_channel",
                me,
                f"my TQ to {next_hop} fell to {tq_to_hop} and probes lose packets",
            )
        return answer(
            "failure", "no_action", me, "my next hop stopped sending OGMs; routing reconverges"
        )


# --- the real backend ------------------------------------------------------------


class OpenAICompatibleLLM:
    """Any OpenAI-compatible endpoint: Ollama, GWDG Academic Cloud, Groq.

    Temperature is fixed at ``LLM_TEMPERATURE`` (0) and the model id is recorded in
    every response, so a results row can always name the model that produced it. The
    client is created lazily, so importing this module never requires the SDK or a key.
    """

    backend = "openai"

    def __init__(
        self,
        *,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        temperature: float = LLM_TEMPERATURE,
        timeout_s: float = 120.0,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        self.model = model or os.environ.get("LLM_MODEL", "")
        self.base_url = base_url or os.environ.get("LLM_BASE_URL", "")
        self._api_key = api_key or os.environ.get("LLM_API_KEY", "not-needed")
        self.temperature = temperature
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._client: Any = None
        if not self.model or not self.base_url:
            raise ValueError(
                "LLM_MODEL and LLM_BASE_URL must be set for the openai backend; "
                "use the mock backend for development"
            )

    def _ensure_client(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                base_url=self.base_url, api_key=self._api_key, timeout=self.timeout_s
            )
        return self._client

    def complete(self, system: str, user: str) -> LLMResponse:
        """One chat completion, retried with backoff on a rate limit or a server error."""
        client = self._ensure_client()
        started = time.perf_counter()
        last_error = ""
        for attempt in range(1, self.max_retries + 1):
            try:
                completion = client.chat.completions.create(
                    model=self.model,
                    temperature=self.temperature,
                    max_tokens=MAX_COMPLETION_TOKENS,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                )
            except Exception as error:  # noqa: BLE001 - provider SDKs raise many types
                last_error = f"{type(error).__name__}: {error}"
                if attempt == self.max_retries or not _is_retryable(error):
                    break
                # Jittered exponential backoff: several runs may share one free tier.
                delay = BACKOFF_BASE_S * (2 ** (attempt - 1))
                time.sleep(delay * (0.5 + random.random()))
                continue
            usage = getattr(completion, "usage", None)
            return LLMResponse(
                text=(completion.choices[0].message.content or "").strip(),
                model=self.model,
                backend=self.backend,
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                latency_s=time.perf_counter() - started,
                attempts=attempt,
            )
        return LLMResponse(
            text="",
            model=self.model,
            backend=self.backend,
            latency_s=time.perf_counter() - started,
            attempts=self.max_retries,
            error=last_error or "no response",
        )


def _is_retryable(error: Exception) -> bool:
    """Rate limits and server errors are worth retrying; a bad request is not."""
    status = getattr(error, "status_code", None) or getattr(error, "status", None)
    if isinstance(status, int):
        return status == 429 or 500 <= status < 600
    text = str(error).lower()
    return any(
        marker in text
        for marker in ("rate limit", "429", "timeout", "temporarily", "overloaded", "503")
    )


# --- selection and parsing -------------------------------------------------------


def build_llm_client(*, backend: str | None = None) -> LLMClient:
    """The client the environment asks for; the mock whenever nothing is configured.

    Defaulting to the mock is deliberate: a missing variable must never silently turn
    a development run into a paid one, and a run that used the mock says so in its
    model id.
    """
    choice = (backend or os.environ.get("LLM_BACKEND", "")).strip().lower()
    if not choice:
        choice = "openai" if os.environ.get("LLM_BASE_URL") else "mock"
    if choice == "mock":
        return MockLLM()
    if choice == "openai":
        return OpenAICompatibleLLM()
    raise ValueError(f"unknown LLM backend {choice!r}; use 'mock' or 'openai'")


def _extract_json(text: str) -> dict[str, Any] | None:
    """The first JSON object in a string, or None.

    Models wrap JSON in prose and in code fences however they were asked not to, so
    the parser takes the outermost balanced ``{...}`` and tries that. Being lenient
    here is not the same as trusting the content: whatever comes out is still only a
    *request*, which the validator judges.
    """
    if not text:
        return None
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start : index + 1])
                except json.JSONDecodeError:
                    return None
                return parsed if isinstance(parsed, dict) else None
    return None


def parse_json_object(text: str) -> tuple[dict[str, Any] | None, str]:
    """``(object, error)`` -- never raises, because a malformed answer is a data point."""
    parsed = _extract_json(text)
    if parsed is None:
        return None, "no JSON object in the response"
    return parsed, ""


def coerce_str_list(value: Any, *, limit: int = 32) -> list[str]:
    """Whatever a model put in a list field, as a short list of strings."""
    if isinstance(value, str):
        return [value][:limit]
    if isinstance(value, Iterable):
        return [str(item) for item in list(value)[:limit]]
    return []
