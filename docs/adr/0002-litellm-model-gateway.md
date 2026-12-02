# ADR-0002: Central model gateway routed by LiteLLM

**Status:** Accepted by founder request (30 Nov 2026) · **Date:** 2026-11-30

## Context
The founder wants to switch between Claude, GPT, Gemini, DeepSeek and others by changing only `provider/model-id` and an
API key, with clear errors when the key does not match the provider. The specification requires a provider abstraction,
budgets, metadata-only traces, and that the model never holds credentials, tools or write access.

## Decision
`ai_gateway.gateway` is the only code that calls a model. It reads `OPSSENTINEL_LLM_MODEL`, `OPSSENTINEL_LLM_API_KEY`
(or the provider's standard variable) and optional `OPSSENTINEL_LLM_API_BASE`; validates the route with
`litellm.get_llm_provider`, checks for a key and detects key/provider mismatches by key prefix; maps provider exceptions
to stable codes and plain-language messages; enforces a per-workspace daily call budget; records an `AgentRun` with
hashes, tokens, cost and latency (never prompts). `ai_gateway.intelligence` holds task prompts and **re-validates every
output in code** (citations must exist verbatim on the cited page; dates and amounts are re-parsed; drafts are screened
for allegations/penalties). No LangGraph or agent framework is introduced.

## Consequences
+ Provider switch is configuration-only. + Deterministic monitoring keeps working when the model is down or unconfigured.
− LiteLLM is a large dependency with a 2026 supply-chain incident on PyPI: the version is pinned exactly
(`litellm==1.111.1`, wheel sha256 `5ade9ddb…ea17e`), and the installed tree was checked for `.pth` startup hooks.
Consider hash-pinned installs (`pip install --require-hashes`) before production.
− Sending real customer documents to any provider still requires the founder's data-handling decision.

## Update — 30 Nov 2026 (final): AI is configured only in the server environment

AI is part of the service OpsSentinel sells. There is no AI configuration anywhere in the product UI — not for customers
and not as an in-app operator console. The OpsSentinel team sets `OPSSENTINEL_LLM_MODEL` (e.g. `azure/<deployment-name>`),
`OPSSENTINEL_LLM_API_KEY`, and for Azure `OPSSENTINEL_LLM_API_BASE`, then verifies with `python manage.py check_ai --test`. Customers only see whether the AI assistant is
available; provider failures show a neutral message, and the exact cause is stored on the `AgentRun` record for the team.
