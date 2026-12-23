# CLAUDE.md — Pakka

Voice agent for Indian D2C Shopify brands: order help, COD confirmation, pay on call. Portfolio project: Shopify dev store + Razorpay test mode only.

- `docs/SPEC.md` is the source of truth for scope. Read the section you need, not the whole file.
- `docs/PLAN.md` is the work, in order. Do one milestone at a time. Its "Done when" is the success criterion. Tick it in the same commit that meets it.
- Not in SPEC.md? Don't build it. Add it to SPEC.md §8 "Later" and say so.

## 1. Think before coding

- State your assumptions. If several readings exist, or a wrong guess would be costly, ask before coding. Otherwise state the assumption and proceed.
- If a simpler approach exists, say so. Push back when warranted.
- For a milestone, give a short plan first, one check per step: `1. [step] → verify: [check]`

## 2. Simplicity first

- The minimum code that meets "Done when". Nothing speculative.
- No features, abstractions, config options or error handling that weren't asked for.
- If 200 lines could be 50, rewrite it. Would a senior engineer call this overcomplicated? Then simplify.

## 3. Surgical changes

- Touch only what the task needs. Match existing style. Don't reformat or refactor neighbouring code.
- Mention unrelated dead code; don't delete it. Remove only what your change made unused.
- Every changed line should trace to the task.

## 4. Goal-driven execution

- Turn tasks into checks: "fix the bug" → a failing test, then make it pass.
- Run `make lint test` before saying done (`make eval` too if agent behaviour changed). Report the actual results, failures included. Never say "should work".
- If the same fix fails twice, stop and report what you tried.

## Architecture rules (never break)

- Policy gate: the LLM only proposes actions. The plain-code gate node in `policy/` decides. Tools in `tools/` are called only by the gate-approved execute node. Never give the LLM direct tool access.
- No write without read-back and a confirming "haan". Numbers in replies come only from tool results.
- Policy decisions live in code, never in prompts. One LangGraph graph per flow. No multi-agent setups.
- `entrypoints/` stay thin: no logic.
- `contracts/` Pydantic models are the single source of truth for shapes. After changing one, run `make gen-types` and commit `openapi.json` + `schema.ts` with it.
- API changes are additive only. Migrations are expand → migrate → contract.
- Python owns the database. `web/` only calls the API.
- New env vars go in `settings.py` (validated at startup).
- Money: Razorpay test mode only, signature check on the raw body, idempotent webhooks, never collect payment details by voice.

## Hard rules

- Never weaken a test, change an expected result, or edit cassettes or generated files (`schema.ts`, `openapi.json`) by hand. Ask first.
- Don't re-record cassettes or call live APIs (LLM, Sarvam, Shopify, Razorpay) without asking; they cost money and quota.
- `unit_tests/` have no network and no DB.
- Don't add dependencies without asking. Say what and why.
- Never read, print or commit `.env`, keys or audio files.
- One branch and one PR per PLAN.md phase, not per milestone. Inside it, small commits, one logical change each (contract, store, tests, wiring), so bisect and revert stay easy. Don't push or merge without asking.
- Manual steps (accounts and keys, test checkouts, voice recordings, real questions from people): prepare what you can, then tell me exactly what to do. Never fake real data with generated data.

## Commands (repo root)

```
make setup | dev | migrate | index | chat | gen-types
make lint test          # before saying done
make eval | sim | eval-audio | eval-rag
cd backend && uv run pytest tests/unit_tests/path_test.py -k name   # single test
```

Stack: Python 3.12 + uv, LiveKit Agents, LangGraph (via LLMAdapter), Sarvam STT/TTS, Gemini + fallback, FastAPI, Postgres 16 + pgvector, Next.js + TypeScript + pnpm. Layout: SPEC.md §11.