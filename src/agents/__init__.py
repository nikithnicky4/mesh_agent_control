"""LLM agent loop: monitor -> planner -> validator -> apply.

tools.py       telemetry tools exposed to the agents (untrusted data)
monitor.py     LLM agent: diagnosis (affected nodes, cause, evidence)
planner.py     LLM agent: picks an action TYPE; bounded rules pick the value
validator.py   plain Python safety layer (no LLM) + digital-twin replay
llm_client.py  one OpenAI-compatible client; mock backend for tests
prompts/       prompt templates, versioned so results stay reproducible
"""
