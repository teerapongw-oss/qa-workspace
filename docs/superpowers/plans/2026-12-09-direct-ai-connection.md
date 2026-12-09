# Direct AI connection (Claude / ChatGPT) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Step 6 asks Claude or ChatGPT itself (through `server.py`) to draft and review the test cases, so a batch takes one click instead of two copy/paste rounds.

**Architecture:** `server.py` keeps the AI key (memory, or Keychain / DPAPI when remembered) and forwards one chat request at a time to one of two fixed hosts. The page reuses the request texts it already builds for copy/paste (draft ①, review ②), runs its existing checks and diff, and keeps copy/paste as the fallback (the only path in the claude.ai view).

**Tech Stack:** Python 3.9+ standard library (`urllib`), single-file `index.html` (vanilla JS), Playwright tests with in-process mock provider servers.

**Spec:** `docs/superpowers/specs/2026-12-09-ai-testcase-generation-design.md` §16

## Global Constraints

- Hosts are fixed: `https://api.anthropic.com` (`POST /v1/messages`, `GET /v1/models`, headers `x-api-key`, `anthropic-version: 2023-06-01`) and `https://api.openai.com` (`POST /v1/chat/completions`, `GET /v1/models`, `Authorization: Bearer`). No URL field. Tests repoint `AI_BASES` in-process only.
- Providers are exactly `claude` and `chatgpt`. No other AI.
- Key never leaves `server.py` toward the page: the page sees `last4` only. Key format: Claude `sk-ant-…`, ChatGPT `sk-…` but not `sk-ant-`; trimmed; no whitespace inside; 20–400 chars.
- Remember: Keychain service `qa-workspace-ai`, account = provider; Windows DPAPI file `ai.json` next to `remember.json`. Jira sign-out does not forget the AI key; **Disconnect** does (memory + remembered copy).
- `AI_TIMEOUT = 180` s; request body to `/api/ai/chat` ≤ 2 MB; output budget `max_tokens` / `max_completion_tokens` = 16000; no temperature sent.
- Log lines stay method + path + status (no prompt, no answer, no key).
- Every new string EN + TH; desktop only.

## Review Focus

1. A key pasted with a trailing space/newline, or a ChatGPT key in the Claude tab (and the reverse) → trimmed / inline error under the key box before anything is sent (T2: `K03`, `K04`).
2. An upstream answer that is not JSON (proxy or captive page) or a connection reset → `ai_unreachable`, a readable message, the page button usable again (T1: `P09`; T3: `F08`).
3. A truncated answer (`stop_reason: max_tokens` / `finish_reason: length`) → stopped with "fewer Stories per batch", nothing half-parsed is accepted (T1: `P07`; T3: `F06`).
4. Cancel in the middle of a call → the page drops the late answer, the batch is back to its start, no double request (T3: `F07`).
5. `server.py` restarted with a remembered key → status says connected, models reloaded on demand (T1: `P11`).

---

### Task 1: server.py — key storage, `/api/ai/*`, provider adapters, error mapping

**Files:**
- Modify: `server.py` (new section after the Jira storage helpers; routes in `do_GET` / `do_POST`)
- Test: `tests/qa_ai_api.py` (new; HTTP-level against `make_server` + two mock provider servers on 127.0.0.1)

**Interfaces:**
- Produces (HTTP, all need `X-QAWS: 1` + same-origin like `/api/login`):
  - `GET /api/ai/status` → `{connected, provider?, last4?, model?, models?, remembered?, canRemember, rememberIn}`
  - `POST /api/ai/connect {provider, key, remember}` → `200 {connected:true, provider, last4, models:[{id,label}], model, remembered, rememberFailed?}`; errors `ai_input` 400, `ai_key_format` 400, `ai_rejected` 401, `ai_forbidden` 403, `ai_quota` 429, `ai_unreachable` 502, `ai_upstream` 502
  - `POST /api/ai/model {model}` → `200 {model}`; `ai_input` when the id is not one of the listed models
  - `POST /api/ai/disconnect {}` → `200 {connected:false}`
  - `POST /api/ai/chat {system, prompt}` → `200 {text, truncated, usage:{input, output}, model}`; plus `ai_not_connected` 409, `ai_model` 404, `ai_busy` 503 (5xx/529), `ai_timeout` 504
- Python: `AI_BASES = {'claude': 'https://api.anthropic.com', 'chatgpt': 'https://api.openai.com'}`; `class AiConfig(provider, key, via)`; `ai_models(cfg) -> list[dict]`; `ai_chat(cfg, model, system, prompt) -> dict`

- [ ] Step 1: write `tests/qa_ai_api.py` checks `P01`–`P12`: connect ok (models listed, newest first; ChatGPT list keeps chat models only — drops `text-embedding-*`, `whisper-*`, `tts-*`, `dall-e-*`, `*-realtime-*`, `*-audio-*`, `*-transcribe*`, `omni-moderation-*`); wrong prefix → `ai_key_format` without any upstream call; upstream 401 → `ai_rejected`; chat sends the right shape (Anthropic: `system` top-level, `messages=[{role:user}]`, `max_tokens:16000`, headers; OpenAI: `messages=[system,user]`, `max_completion_tokens:16000`, Bearer); `P07` truncated → `truncated:true`; 429/`insufficient_quota`/"credit balance" → `ai_quota`; `P09` HTML 200 / reset → `ai_unreachable`; status never contains the key; disconnect clears memory + Keychain stand-in; `P11` restart with remembered key → connected; body > 2 MB → 413; chat before connect → `ai_not_connected`
- [ ] Step 2: run `python3 tests/qa_ai_api.py` → FAIL (routes missing)
- [ ] Step 3: implement in `server.py` (reuse `_opener()`, `_err`, `_keychain_run`, `DPAPI`)
- [ ] Step 4: run → all pass; run `qa_server.py`, `qa_gate.py`, `qa_account.py` → still green
- [ ] Step 5: commit

### Task 2: page — "Connect an AI" card with the how-to-get-a-key guide

**Files:**
- Modify: `index.html` (step 6 setup: card above the batch settings; state `S.ai`)
- Test: `tests/qa_ai_direct.py` part K (new; local mode with mock providers patched into `server.AI_BASES`)

**Interfaces:**
- Consumes: Task 1 routes
- Produces: `S.ai = {connected, provider, last4, models, model, remembered}`; `aiRefresh()`; `aiOn() -> bool` (local mode and connected); card ids `#aiCard`, `#aiProv` (radio `name=aiprov` values `claude|chatgpt`), `#aiKey`, `#aiRemember`, `#aiConnect`, `#aiModel`, `#aiDisconnect`, `#aiGuide`, message `#aiMsg`

- [ ] Step 1: checks `K01`–`K10`: card shown in local mode only (not in connector mode); two provider tiles Claude / ChatGPT; guide per provider = numbered steps + links (`https://platform.claude.com/settings/keys`, `https://platform.openai.com/api-keys`, billing `https://platform.openai.com/settings/organization/billing/overview`) opening in a new tab + notes (subscription not included, add credit, key shown once, Story text goes to the provider); `K03` empty / wrong-prefix key → inline error under `#aiKey`, focus there, no request; `K04` key with spaces around is accepted; connect → "Connected to Claude · key …abcd" + model drop-down; model choice persists after reload; disconnect → card back to the form; Thai text; keyboard order
- [ ] Step 2: run → FAIL
- [ ] Step 3: implement
- [ ] Step 4: run → pass
- [ ] Step 5: commit

### Task 3: page — one-click flow per batch

**Files:**
- Modify: `index.html` (batch view: when `aiOn()` the copy/paste blocks fold under "Use copy/paste instead")
- Test: `tests/qa_ai_direct.py` part F

**Interfaces:**
- Consumes: `aiOn()`, `S.ai`, existing `gPack1()/gPack2()` request builders, existing answer check (`#g6Check1/#g6Check2` paths), `gDiff`, `#g6Accept`
- Produces: `#g6Gen` button, `#g6GenSt` status (with token usage), `#g6Cancel`; `gGenerate()`

- [ ] Step 1: checks `F01`–`F10`: one click → draft request + review request reach the mock in that order, page shows the diff and Accept; review request carries no draft history (fresh request); draft with ❌ → one automatic fix request containing the error list, then OK; `F05` still ❌ after the fix → stop, errors listed, "Try again" + "Use copy/paste instead"; `F06` truncated → message says fewer Stories per batch, nothing accepted; `F07` Cancel mid-call → late answer ignored, button back; `F08` unreachable → readable error; after Accept the next batch starts by itself when its Stories have sources, otherwise stops at the sources; usage tokens shown; export still needs the approval tick; copy/paste path still works when connected
- [ ] Step 2: run → FAIL
- [ ] Step 3: implement
- [ ] Step 4: run → pass; run `qa_ai_gen.py`, `qa_ai_gen2.py`, `qa_autoread.py` → green
- [ ] Step 5: commit

### Task 4: docs, full regression, delivery

- [ ] README EN/TH: how to connect Claude / ChatGPT, where to get the key, costs, data note; design doc §16 status
- [ ] Full regression on a frozen copy (`/tmp/run_all2.sh`), `run_ui.py`; fix until zero failures
- [ ] Desktop screenshots of the card and the flow (EN/TH) reviewed
- [ ] Commit with attribution; bundle for the user to push

---

## Addendum (spec §17): your company's AI

### Task 5: server.py — provider `company`
- `AiConfig(provider, key, via, base=None, auth='x-api-key')`; `company_base(url) -> (base, problem)`; `ai_key_problem('company', key)` generic (`[A-Za-z0-9._~+/=:-]{8,4000}`).
- `_ai_request` builds `base + path` for company, header `x-api-key` or `Authorization: Bearer`; on certificate failure (company only) retries once with the System keychain certificates (`security find-certificate -a -p /Library/Keychains/System.keychain`), else `ai_cert` (502).
- `ai_models` for company: `/v1/models`; not available → one ping `/v1/messages` (max_tokens 16) with the given model; models = given model first.
- Remember: payload `v2:` + base64(JSON {k,b,m,a}) for company (Keychain password / DPAPI blob); Claude/ChatGPT unchanged.
- Tests: `tests/qa_ai_company.py` part S (https mock gateway, CA from openssl).

### Task 6: page — third choice, paste-it-all box, guide, errors (EN/TH)
- Radio `aiProv-company`; `aiParseCompany(text) -> {base, key, model, auth}`; `#aiPaste`, `#aiUrl`, `#aiKey`, `#aiModelIn`; paste clears itself; guide `#aiGuide` for company; `AI_NAME('company')`.
- Tests: `qa_ai_company.py` part U (paste formats, connect, Generate with AI through the mock gateway, Thai, errors).

### Task 7: README EN/TH, full regression, delivery
