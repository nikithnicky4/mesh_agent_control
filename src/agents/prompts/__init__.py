"""Prompt templates, versioned as files so a result can name the prompt that produced it.

A prompt is an experimental parameter. If the wording changes, every run made before
the change is no longer comparable with the runs made after it (threat L3), so the
templates live in files whose names carry a version (``single_agent.v1.md``), the
version is written into every results row and every entry of ``logs/llm/*.jsonl``, and
a change means a new file rather than an edit.

Each template is one Markdown file with a ``## SYSTEM`` section and a ``## USER``
section. The USER section is a format string whose placeholders are filled from the
observation; the SYSTEM section is constant. An HTML comment at the top records what
the template is for -- it is stripped before the prompt is sent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class PromptTemplate:
    """A versioned template: a constant system message and a formattable user message."""

    version: str
    system: str
    user: str

    def render(self, **fields: object) -> tuple[str, str]:
        """``(system, user)`` with the placeholders filled in.

        A missing placeholder raises, rather than sending a prompt with a literal
        ``{gateway}`` in it -- a malformed prompt must fail loudly during development,
        not quietly degrade a run.
        """
        return self.system, self.user.format(**fields)


@lru_cache(maxsize=8)
def load_prompt(version: str) -> PromptTemplate:
    """Load ``<version>.md`` from this directory."""
    path = PROMPT_DIR / f"{version}.md"
    if not path.exists():
        available = sorted(p.stem for p in PROMPT_DIR.glob("*.md"))
        raise FileNotFoundError(f"no prompt {version!r}; available: {available}")
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    if "## SYSTEM" not in text or "## USER" not in text:
        raise ValueError(f"prompt {version!r} needs a '## SYSTEM' and a '## USER' section")
    system_part, user_part = text.split("## USER", 1)
    system = system_part.replace("## SYSTEM", "", 1).strip()
    return PromptTemplate(version=version, system=system, user=user_part.strip())
