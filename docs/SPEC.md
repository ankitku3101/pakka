# Pakka — Product Spec

> **Baat karo, order pakka.**
> Voice agents that confirm, track and collect, in one call.

Status: MVP spec, v2 (21 Dec 2026). This file is the source of truth for scope.
If something is not in **MVP features** or **Engineering requirements**, it is not being built yet.
Stack, repo layout, boundaries and commands are in §10–§13.

---

## 0. Engineering focus

What makes Pakka hard, and what it is built to demonstrate:

- **Real-time:** streaming turns under 800 ms, barge-in, turn-taking.
- **Live dialogue with a person:** multi-turn Hinglish conversation, read-back before any change.
- **Real data:** real voice recordings and real test checkouts, no generated datasets.
- **Evals that gate CI**, not checks run by hand.
- **RAG with measured retrieval** (full-text, vector and hybrid compared; the best one answers).
- **Traces and ₹ cost per call.**
- **Concurrency (stretch):** 5 simultaneous calls, checked with one script.
- **Money safety:** policy gate outside the LLM's reach, idempotent webhooks, reconciliation.

## 1. The problem

Small Indian D2C brands on Shopify lose money and time on three kinds of order calls:

1. **COD orders that never get accepted.** Cash on delivery is still a large share of
   Indian D2C orders (one 2026 industry survey puts it around 45%), and COD return-to-origin
   rates of 25–30% are commonly reported. Brands call to confirm before dispatch, by hand or
   with press-1/press-2 IVRs.
2. **"Where is my order?" calls.** The most common post-purchase question; repetitive.
3. **COD orders that could have been prepaid.** Many customers would pay by UPI if asked at
   the right moment, but confirmation and payment are separate systems.

**Why AI (not an IVR):** callers speak freely in Hindi, English and Hinglish, correct
themselves mid-sentence ("nahi, woh doosra wala order") and ask policy questions.

**Why not a general assistant (Gemini/ChatGPT voice):** it can't see the store's orders, act on
them, run on the store's call flow, or take a payment and confirm it on the same call.

## 2. Who it's for

- **Buyer:** founder or ops lead of a small-to-mid Indian D2C brand on Shopify
  (~50–2,000 orders/day), no dedicated call team.
- **End user:** the brand's shopper, on a call, in Hindi, English or Hinglish.
- **Honest framing:** portfolio-grade product on a Shopify development store and Razorpay
  **test mode**. Complete, demoable, measured. Not serving real merchants in v1.

## 3. MVP features (5)

### F1. Order-help call (inbound)
- Identifies the order by **order number + last 4 digits of phone**.
- Answers **status and delivery timeline** from live order data.
- **Return eligibility** checked by policy code; eligible returns created after read-back.
- Answers **policy, shipping and product questions** via RAG over the store's policy
  pages, FAQ and product descriptions; names its source or says it doesn't know.
- **Escalates** (ticket with summary, no live transfer) when out of policy, asked for a human,
  caller is angry, or the agent is unsure twice.

**Done when:** a Hinglish caller can get status, start an eligible return, be refused an
ineligible one with the reason, get a sourced policy answer, and be escalated, on a web call.

### F2. COD confirmation call (outbound)
- Triggered by Shopify `orders/create` webhook for COD orders, via a job queue.
- Only **9:00–21:00 IST**; otherwise queued. Up to **2 retries** on no answer.
- Outcome written to the order as tag + note: `pakka:confirmed`, `pakka:address-changed`,
  `pakka:cancelled`, `pakka:suspicious`. New addresses are read back before saving.
- The "outbound call" rings in the browser call UI (see Not building).

**Done when:** a COD test order produces a call, and each of the 4 outcomes is written correctly.

### F3. Pay on call (COD → prepaid)
- Agent offers prepaid; creates a **Razorpay Payment Link** (test mode) for the exact amount.
- Link shown in the call UI and sent via Razorpay's own notify.
- **The new part:** the live call keeps talking naturally while waiting (up to 3 minutes) for
  the verified webhook, then confirms on the same call. The wait never blocks the audio loop.
- Success → `pakka:prepaid`. Failure/timeout → stays COD, said out loud, never double-tagged.
- Never collects card numbers, UPI PINs or OTPs by voice.

**Done when:** a test payment made mid-call is confirmed on the same call; a failed or abandoned
payment leaves the order unchanged.

### F4. Ops dashboard
- **Call list:** time, flow, language, outcome, duration, **₹ cost**.
- **Call detail:** transcript, graph path (which nodes ran), tool calls, policy decisions,
  per-turn **latency waterfall** (end of speech → STT final → first LLM token → first audio),
  per-call cost breakdown (LLM tokens, STT seconds, TTS characters).
- **Totals:** resolution, escalation and COD confirmation rates; p50/p95 latency; ₹ per call.
- **Eval page:** latest eval results and history.

**Done when:** every call from F1–F3 shows transcript, path, tools, outcome, latency and cost.

### F5. Eval gate
- **Real-audio set:** 150+ real recordings from 5+ speakers (with consent) of order numbers,
  amounts, PIN codes and addresses in Hindi/English/Hinglish. Scored on **entity accuracy**
  (did "pachpan" become 55?), not just word error rate.
- **Retrieval set:** 50 real questions with the correct source passage; recall@5, MRR,
  faithfulness of answers.
- **Scenario set:** 40+ multi-turn scenarios in LiveKit's simulation format (simulated caller
  persona + expectations, labelled as test fixtures), plus deterministic pytest checks on tools,
  outcomes and safety rules using LiveKit's in-process testing and recorded LLM responses.
- **CI:** unit, cassette and deterministic checks on every push; LiveKit simulations on merge to
  main and on demand; retrieval and audio evals nightly. Any safety-rule failure fails the build.

**Done when:** CI blocks a PR that breaks a scenario, and the three eval reports are published.

## 4. Engineering requirements

| Requirement | Target |
|---|---|
| Turn latency (end of speech → first audio), web calls | p50 < 800 ms, p95 < 1,500 ms |
| Concurrency (stretch) | 5 simultaneous calls (LiveKit free-plan cap), p95 measured with one script |
| Barge-in | agent stops within ~300 ms; history keeps only what was actually spoken |
| LLM resilience | fallback model on error/timeout, mid-call, without dropping the call |
| Reconciliation | a job finds and fixes drift between Razorpay, Shopify tags and the DB |
| Durability | graph state checkpointed to Postgres; a worker restart mid-call doesn't lose state |
| Observability | OpenTelemetry traces for every turn, node, tool and provider call |
| Scenario pass rate | ≥ 90%; safety checks 100% |
| Running cost | ≤ ₹500 for 12 months (free tiers + test mode) |

### Agent framework decisions
- **LangGraph** defines each call flow as a graph; runs inside **LiveKit Agents** through the
  LangChain plugin's `LLMAdapter`, streaming tokens straight to TTS.
- **The policy gate is a plain-code node.** The LLM proposes an action; the gate node decides;
  only approved actions reach a tool. No tool is callable by the LLM directly.
  The boundary between suggestion and action is a specific node you can point at.
- Graph state is checkpointed in Postgres (thread = call id).
- No multi-agent systems, no "deep agents". One graph per flow.

## 5. Safety rules (never broken)

1. Says it is an AI assistant at the start of every call.
2. **No write without read-back** and a confirming "haan".
3. **Numbers only from tools** (grounding check on every reply).
4. **No payment details by voice.** Payments only through Razorpay links.
5. Outbound calls only 9:00–21:00 IST.
6. Policy decisions live in code, never in the prompt.
7. Never reads out full phone numbers or addresses.

## 6. Data

- **Orders:** real test checkouts on a Shopify development store (COD via manual gateway).
- **Payments:** Razorpay test mode only.
- **Knowledge:** the demo store's own policy pages, FAQ and product descriptions.
- **Audio eval set:** real recordings with written consent; speakers' personal data never used.
- **Scenarios:** clearly labelled test fixtures. Nothing generated is presented as real usage.

## 7. NOT building (v1)

- Real phone numbers / PSTN outbound to Indian numbers (browser calls only)
- Abandoned-cart recovery calls
- WhatsApp integration
- Languages beyond Hindi, English, Hinglish
- Voice cloning, custom voices, training or fine-tuning any model
- Speech-to-speech models (cascade STT → LLM → TTS only)
- Multi-agent setups, deep agents, autonomous planning
- Live call transfer to a human (tickets only)
- Real refunds or any money movement outside test-mode links
- Multi-tenant SaaS: merchant sign-up, auth, billing, onboarding
- Integrations other than Shopify and Razorpay
- Paid observability tools (LangSmith etc.), self-improving prompts, A/B tests
- Mobile app, on-prem, compliance certifications
- Upsell beyond the single prepaid offer in F3

## 8. Later (parking lot)

New ideas go here, not into the code.

- One real outbound call over SIP for the demo video
- Expose Pakka's tools as an MCP server
- Cart recovery flow
- More Indian languages
- LLM-as-judge for tone, calibrated against human labels

## 9. MVP is done when

- F1–F5 meet their "Done when" lines and engineering requirements are measured.
- Real numbers (whatever they are) are published in the README: latency p50/p95 (and under load, if measured), entity accuracy, recall@5, scenario pass rate, ₹ per call.
- Public demo page: visitor picks a demo order and talks to Pakka; rate limits + kill switch.
- README + 60–90 s demo video + write-up on building a real-time voice agent.

## 10. Tech stack

- **Python 3.12**, uv, Pydantic, pydantic-settings
- **Voice:** LiveKit Agents (Silero VAD), Sarvam STT/TTS
- **Agent:** LangGraph inside LiveKit via `livekit.plugins.langchain.LLMAdapter`;
  Postgres checkpointer; Groq primary + Gemini fallback (Gemini rate-limits harder)
- **API:** FastAPI (webhooks, LiveKit tokens, dashboard data)
- **Data:** Postgres 16 + pgvector, full-text search, plain SQL migrations, psycopg 3
- **Integrations:** Shopify Admin API (dev store), Razorpay (test mode only)
- **Observability:** OpenTelemetry
- **Web:** Next.js + TypeScript, pnpm, LiveKit client SDK, openapi-typescript, Tailwind + shadcn/ui
- **Quality:** ruff, mypy, pytest, pytest-recording (cassettes); eslint, vitest; GitHub Actions

## 11. Repo layout

```
backend/                      # ONE Python package, ONE Docker image, 3 processes
  Dockerfile
  langgraph.json              # graphs for LangGraph Studio
  scenarios.yaml              # LiveKit simulation scenarios
  src/pakka/
    entrypoints/              # thin: api.py, agent.py, jobs.py (no logic here)
    graphs/
      f1_order_help/          # graph.py state.py nodes.py prompts.py
      f2_cod_confirm/
      f3_pay_on_call/
    policy/                   # pure rules + policy gate node (no LLM)
    tools/                    # only called by the gate-approved execute node
    contracts/                # Pydantic models shared by API, graphs, tools
    voice/ llm/ knowledge/ stores/ payments/ jobs/ api/ telemetry/ evals/
    db/                       # migrations/, queries
    settings.py               # all env vars, validated at startup
  tests/
    unit_tests/               # no network, no DB
    integration_tests/        # DB + recorded API calls
    cassettes/                # recorded LLM/Shopify/Razorpay responses
  eval-data/                  # manifests only; audio files not in git
web/                          # Next.js; deployed separately (Vercel, root dir web/)
  src/lib/api/schema.ts       # GENERATED from openapi.json; never edit by hand
contracts/openapi.json        # GENERATED from FastAPI; committed
infra/                        # docker-compose.yml (local), compose.prod.yml (VM)
docs/
  SPEC.md                     # scope, stack, layout, rules (source of truth)
  PLAN.md                     # milestones, in order
  decisions.md                # choices + measured numbers
  policies/                   # demo store policy + FAQ pages
CLAUDE.md                     # agent instructions (repo root)
```

**Deployables:** `web/` (Vercel) and one backend image run as three processes
(`api`, `agent`, `jobs`) on a VM, always on the same image tag.

## 12. Boundaries (prevent cross-language bugs)

- **Python owns the database.** Web never connects to Postgres; it only calls the API.
- **Pydantic models in `contracts/` are the single source of truth** for shapes and enums.
  Changing one means `make gen-types` and committing `openapi.json` and `schema.ts` together;
  `make lint` fails if they are stale.
- API changes are **additive** (add fields; never rename/remove in one step), because web and
  backend deploy separately.
- Migrations are **expand → migrate → contract**, run as a release step before new code starts.
- `settings.py` validates every env var at startup and refuses to start if one is missing.
- Versions pinned: `.python-version`, `uv.lock`, `pnpm-lock.yaml`, `packageManager`.
- Never commit `.env`, keys or audio. Never edit generated files or cassettes by hand.

## 13. Commands (from repo root)

```
make setup       # uv sync, pnpm install
make check-env   # every env var present + each API answers a ping
make dev         # docker compose (db, api, agent, jobs) + pnpm dev
make migrate     # apply SQL migrations
make index       # build knowledge index
make chat        # text-only agent in terminal
make gen-types   # FastAPI -> contracts/openapi.json -> web/src/lib/api/schema.ts
make test        # unit + integration (cassettes) + vitest
make lint        # ruff check, ruff format --check, mypy; eslint, tsc --noEmit; types-in-sync
make sim         # lk agent simulate text --scenarios backend/scenarios.yaml
make eval        # deterministic scenario checks -> backend/eval-results/
make eval-audio  # real-audio entity accuracy
make eval-rag    # retrieval recall@5 / MRR / faithfulness
make build       # next build + backend docker image
```

Single test: `cd backend && uv run pytest tests/unit_tests/path_test.py -k name`
Re-record cassettes: `cd backend && uv run pytest --record-mode=rewrite tests/integration_tests/x`

## Sources

- COD share and RTO rates: https://base.com/en-IN/blog/?p=21238 and
  https://base.com/en-IN/blog/manual-vs-automated-inventory-management/
- LiveKit + LangGraph: https://docs.livekit.io/agents/models/llm/langchain