# Pakka — Build Plan

Milestones are small, verifiable steps. Do them in order.
Each ends with `make lint test` green and a commit. Tick the box when done.
Anything not in SPEC.md goes to SPEC.md §8 "Later", not into this plan.

Milestones marked **(cut)** can be dropped to ship sooner.
Milestones marked **(manual)** need a human step (accounts, test checkouts, real questions, voice
recordings). Claude prepares everything it can, then says exactly what to do. Never replace these
with generated data.

**Ship F1 end to end by voice (Phases 0–3) before starting F2.** A working voice demo of one flow
beats five half-finished flows.

Tip: start each session with "Do PLAN.md 1.2" and `/clear` between milestones to save credits.

---

## Phase 0 — Setup

- [x] **0.1 Scaffold.** Layout from SPEC.md §11; `backend/` (uv, ruff, mypy, pytest with
  `unit_tests/` + `integration_tests/` + `cassettes/`), `web/` (Next.js, eslint, vitest),
  `.python-version`, `packageManager` in web's package.json, root Makefile.
  *Done when:* `make setup lint test` passes locally.
- [x] **0.1b One image, three processes.** `backend/Dockerfile`; `pakka.entrypoints.{api,agent,jobs}`
  as thin starters; `settings.py` (pydantic-settings) fails fast on missing env vars;
  `infra/docker-compose.yml` runs db + api + agent + jobs from the same image; `/healthz` on the API.
  *Done when:* `make dev` starts everything; removing an env var stops startup with a clear error.
- [x] **0.1c Contracts pipeline.** `contracts/` Pydantic models → FastAPI → `contracts/openapi.json`
  → `web/src/lib/api/schema.ts` via `make gen-types`; `make lint` fails if generated files are stale.
  *Done when:* changing a model without regenerating fails lint.
- [x] **0.1d CI.** GitHub Actions with path filters: backend jobs (ruff, mypy, unit + cassette
  integration tests), web jobs (eslint, tsc, vitest, build), and a types-in-sync job that always runs.
  *Done when:* a PR touching only `web/` skips backend jobs; the sync job runs on every PR.
- [x] **0.2 Database.** Docker Postgres + pgvector, SQL migrations, `make migrate`.
  Tables: `calls`, `turns`, `tool_calls`, `policy_decisions`, `tickets`, `jobs`, `payments`, `costs`.
  *Done when:* a test writes and reads each table.
- [x] **0.3 Accounts and keys (manual).** LiveKit Cloud, Gemini, a second LLM provider, Sarvam,
  Shopify dev store + custom app token, Razorpay test keys. `make check-env` pings each.
  *Done when:* every API answers.

## Phase 1 — Brain (text only, LangGraph)

- [x] **1.1 Order store (manual: test checkouts).** `OrderStore` protocol, `LocalOrderStore` (tests), `ShopifyOrderStore`
  (get order, tag, note, update address). Place 10 real test checkouts on the dev store.
  *Done when:* unit tests pass; an integration test reads and tags a real dev-store order.
- [x] **1.2 Policy rules.** Pure functions: return eligibility, calling hours,
  retries, escalation triggers, "strictest rule wins", all reasons recorded.
  *Done when:* table-driven tests cover every rule and edge date.
- [x] **1.3 Tools.** `get_order_status`, `check_return_eligibility`, `create_return_request`,
  `update_address`, `set_cod_outcome`, `escalate_to_human`. Each validated (Pydantic) and logged.
  *Done when:* unit tests pass.
- [x] **1.4 F1 graph.** `graphs/f1_order_help/{graph,state,nodes,prompts}.py`. LangGraph
  `StateGraph`: understand → propose action → **policy gate node (plain code)** → confirm
  (read-back) → execute tool → respond. LLM has no direct tool access. Register in `langgraph.json`.
  *Done when:* a test proves an LLM-proposed write is blocked when policy denies it or the caller
  hasn't confirmed; the graph opens in LangGraph Studio.
- [x] **1.5 LLM fallback + checkpointing.** Chat model with fallback to the second provider on
  error/timeout; Postgres checkpointer (thread = call id).
  *Done when:* a test kills the primary mid-conversation and the graph continues; a restarted
  process resumes a thread.
- [x] **1.6 Grounding check.** Flags any number in a reply not present in tool results;
  regenerate once, then safe fallback reply.
  *Done when:* unit tests with crafted replies pass.
- [x] **1.7 `make chat`.** Terminal conversation with the F1 graph.
  *Done when:* status, return, refusal and escalation work in Hinglish in the terminal.

## Phase 2 — Retrieval

- [ ] **2.1 Knowledge base.** Write the demo store's policy pages + FAQ; pull product descriptions
  from the dev store. Chunk, embed, index with Postgres full-text + pgvector.
  *Done when:* `make index` builds the index from scratch.
- [ ] **2.2 Hybrid search.** Full-text + vector, RRF fusion.
  *Done when:* `search()` returns passages with source names and scores.
- [ ] **2.2b Reranker (cut).** Add a reranker; measure its latency. If it breaks the turn budget,
  rerank only low-confidence queries.
  *Done when:* hybrid vs hybrid + rerank numbers are in `docs/decisions.md`.
- [ ] **2.3 Retrieval eval set (manual: real questions).** 50 real questions (ask friends what they'd ask a store) with the
  correct passage. Report recall@5, MRR for full-text only, vector only, hybrid.
  *Done when:* the comparison table is in `docs/decisions.md`.
- [ ] **2.4 Answer node.** `answer_question` in the graph: answers from retrieved passages, names
  the source, says "pata nahi" below a score threshold. Faithfulness checked on the 50 questions.
  *Done when:* 0 invented policies on the eval set.

## Phase 3 — Voice

- [ ] **3.1 First voice call.** LiveKit agent worker; F1 graph via `langchain.LLMAdapter`;
  Next.js call page (add Tailwind + shadcn/ui here) + token endpoint. English first.
  *Done when:* a full order-status conversation works by voice in the browser.
- [ ] **3.2 Real-audio eval set (manual: recordings with consent).** Record 150+ utterances from 5+ speakers (consent form) of order
  numbers, amounts, PIN codes, addresses. Store with expected entities. `make eval-audio`.
  *Done when:* the set and its scorer exist.
- [ ] **3.3 Compare STT/TTS (cut).** Default is Sarvam. Only if time allows: compare one
  alternative on the real-audio set (entity accuracy + latency).
  *Done when:* numbers are in `docs/decisions.md`.
- [ ] **3.4 Barge-in.** Interruptions stop TTS; history trimmed to words actually played.
  *Done when:* a test proves the trim; a manual interruption works.
- [ ] **3.5 Tracing + cost.** OpenTelemetry spans per turn, graph node, tool and provider call;
  per-turn latency and per-call ₹ cost written to the DB from a price table in config.
  *Done when:* every call has latency and cost rows.
- [ ] **3.6 Latency tuning.** Streamed tokens to TTS, sentence chunking, smaller prompts, fixed
  acknowledgements via custom stream while tools run, nearest regions. 30 calls before/after.
  *Done when:* p50/p95 are in `docs/decisions.md` (honest numbers).
- [ ] **3.7 Call safety.** AI disclosure, read-back phrasing, escalation close, silence handling.
  *Done when:* scenarios for each exist and pass.

> **Checkpoint: F1 demo.** Before Phase 4, record a short demo of F1 by voice (status, return,
> refusal, policy answer, escalation) and publish it. Don't start F2 until this exists.

## Phase 4 — COD confirmation (F2)

- [ ] **4.1 Webhook → job queue.** Shopify `orders/create` (HMAC verified) → `jobs` for COD orders;
  scheduler respects 9:00–21:00 IST; Postgres-backed queue (`SELECT … FOR UPDATE SKIP LOCKED`).
  *Done when:* a night order is scheduled for 9:00; two workers never take the same job.
- [ ] **4.2 F2 graph + outbound UI.** Job rings the browser call UI; F2 graph; outcome written.
  *Done when:* all 4 outcomes land correctly on dev-store orders.
- [ ] **4.3 Retries + scenarios.** No answer → retry ×2; 10 F2 scenarios.
  *Done when:* retries tested; scenarios pass.

## Phase 5 — Pay on call (F3)

- [ ] **5.1 Payment link + webhook.** `create_payment_link`; Razorpay webhook,
  signature check on raw body, idempotent.
  *Done when:* tests cover duplicate and forged webhooks.
- [ ] **5.2 Non-blocking wait.** The live call awaits the payment event (3-min timeout) while still
  talking; confirms on the same call; tags `pakka:prepaid`.
  *Done when:* paying mid-call is confirmed on the call; audio never stalls while waiting.
- [ ] **5.3 Failure paths.** Failed payment, timeout, caller hangs up, duplicate event.
  *Done when:* each tested; order stays COD on failure; never double-tagged.
- [ ] **5.4 Reconciliation job.** Every 10 min: compare Razorpay link status, Shopify tags, DB; fix
  drift; log every fix.
  *Done when:* a test that kills the process between "paid" and "tagged" is repaired by the job.

## Phase 6 — Evals in CI (F5)

- [ ] **6.1 Scenarios.** 40+ scenarios across F1–F3 in `backend/scenarios.yaml` (LiveKit simulation
  format: persona, opening line, steps, expectations); `make sim` runs them.
  *Done when:* all scenarios run and results are saved.
- [ ] **6.2 Deterministic checks.** pytest tests using LiveKit's in-process testing
  (`session.run(...)` / `result.expect`) for tool calls, outcomes and every safety rule, with
  recorded LLM responses so they run free in CI. `make eval` writes `backend/eval-results/`.
  *Done when:* each safety rule has at least one test that fails if the rule is broken.
- [ ] **6.3 CI gate.** Every push: unit + cassette tests + deterministic checks. Merge to main and
  manual trigger: LiveKit simulations. Nightly: retrieval + audio evals. Fail on any safety failure
  or pass-rate drop.
  *Done when:* a deliberately broken PR is blocked.
- [ ] **6.4 Concurrency check (cut).** One script that starts 5 simulated callers at once
  (labelled fixtures) and records p95 latency and errors.
  *Done when:* numbers are in `docs/decisions.md`.

## Phase 7 — Dashboard (F4)

- [ ] **7.1 Call list + detail.** Transcript, graph path, tools, policy decisions, outcome.
  *Done when:* every call from phases 3–5 is visible.
- [ ] **7.2 Latency, cost, totals.** Waterfall per turn; ₹ breakdown; rates; p50/p95.
  *Done when:* numbers match a SQL check.
- [ ] **7.3 Eval page (cut).** Latest results + history for all three eval sets.
  *Done when:* a failing scenario shows its transcript.

## Phase 8 — Ship

- [ ] **8.1 Deploy.** Web on Vercel (root dir `web/`); Postgres on a free host; one backend image
  on a free VM via `infra/compose.prod.yml` (api, agent, jobs, same tag). Migrations run as a
  separate release step before the new image starts. Per-IP rate limit, daily minute cap, kill switch.
  *Done when:* a call works on the public URL; the kill switch stops new calls; a deploy with a new
  migration works without downtime.
- [ ] **8.2 Public demo mode.** Pick a demo order, talk, see the call in a read-only dashboard.
  *Done when:* a friend uses it without instructions.
- [ ] **8.3 README, video, write-up.** Hero + subtitle, 60–90 s video, architecture diagram, real
  numbers, write-up.
  *Done when:* published and linked from the repo description.