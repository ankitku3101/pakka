# Decisions and measured numbers

## Retrieval: full-text vs vector vs hybrid (PLAN 2.3, 24 Dec 2026)

**Set:** 50 real shopper questions from public question titles on Quora (47), TechEnclave,
DesiDime and the Shopify Community forum (1 each). PLAN said "ask friends". The user chose
public forum questions instead, because a first AI-written set was rejected as not real. The
text is as the asker wrote it. On Quora that is the wording kept in the URL, because the page
title rewrites "How do I" to "How to". Each row in `backend/eval-data/retrieval.csv` keeps its
source URL, and question pages don't show who asked.

Each question is labelled with every passage in the knowledge index (`make index`: 4 policy
pages and 1 product, 29 chunks) that answers it. 10 questions have no answer in the store's
pages, such as refusing a COD parcel or a damaged-item return. They are kept for "pata nahi"
(PLAN 2.4) and not scored here. 40 are scored.

**Run:** `make eval-rag`. Top 5 per question, same Gemini `gemini-embedding-001` (768-d) query
vector for every mode.

| Search | recall@5 | hits / 40 | MRR |
|---|---|---|---|
| Full-text only | 0.72 | 29 | 0.60 |
| Vector only | 0.93 | 37 | 0.72 |
| Hybrid (RRF, k=60) | 0.80 | 32 | 0.67 |

Re-run on 25 Dec 2026, after a "Lost or undelivered parcels" section was added to shipping.md
(PLAN 2.4) and one question was relabelled to it. The first run, on 28 chunks, gave full-text
0.72 / 0.59, vector 0.90 / 0.69 and hybrid 0.80 / 0.65.

recall@5 here means at least one correct passage in the top 5 (a hit rate). MRR is the mean of
1/rank of the first correct passage, 0 when none is in the top 5.

**Reading:** on this set, vector search alone beats hybrid, by 5 of 40 questions. The likely
cause, which hasn't been measured, is the full-text side. It ORs every word of the question
(`search.py`), so long, wordy questions match many chunks on common words like "order",
"return" and "delivery". RRF then gives that noisy list equal weight. The set is small, so a
gap of 4 questions is a direction, not a firm result.

**Limits of this set:**
- **Written, not spoken.** The questions are typed English forum titles. Real callers speak
  Hinglish, and their sentences are shorter.
- **Asked of other stores.** 19 questions name Amazon or Flipkart. Others name AliExpress,
  Alibaba, Zara, Urban Outfitters, Dress Lily, VijaySales or DTDC. Brand names are left as
  written.
- **One labeller, so far.** Claude labelled the answers and a review agent checked them. The
  user has not reviewed them yet.
- **Small index.** 29 chunks, so a top-5 hit is easier than it would be on a larger store.

**Decision (2.4):** answers use vector search only (`tools/knowledge.py`). The hybrid code and
this table stay, and the table gets re-run once there are spoken Hinglish questions (PLAN 3.2),
where keyword matches on names may matter more.

## "Pata nahi" threshold (PLAN 2.4, 24 Dec 2026)

A passage is passed to the reply only if its cosine similarity to the question is at least
**0.62** (`MIN_SIMILARITY`). Calibration on the 50 questions against the first 28-chunk index,
best vector similarity per question:

| Questions | Best similarity |
|---|---|
| 40 answered by the pages | 0.634 – 0.752 |
| 10 not answered by the pages | 0.589 – 0.707 |

The lowest similarity of a correct passage was 0.628, so 0.62 loses none. The two groups
overlap from 0.634 to 0.707, so no threshold separates them: at 0.70 about 20 answered
questions would lose their passages. The threshold only removes clearly off-topic questions
(1 of 10 here). For the rest, the reply rule does the work: answer only from the passages, and
say "pata nahi" when none of them answers. The faithfulness run checks that rule.

## Answer faithfulness (PLAN 2.4)

`make eval-answers` runs the real search and reply step (the F1 respond node, grounding check
included) on the 50 questions and writes each reply with its passages to
`backend/eval-results/`. Claude checked every reply against its passages. A reply fails if it
states any policy, consequence, option or promise its passages don't. The count is strict, so a
small overreach counts as a failure.

| Run | Change before the run | Replies with an unsupported claim | Notes |
|---|---|---|---|
| 1 (24 Dec) | none | 4 of 50 | Invented what happens when a COD parcel is refused; "you can ask the courier for earlier delivery"; "refund possible" for a parcel that never arrived; "the team will change the address" |
| 2 (25 Dec) | reply rule: "add no consequence, option or promise the passages don't state" | 2 of 49 | Never-arrived refund again; address change again. Question 50 hit Groq's 100-requests-a-day cap |
| 3 | the store's pages now cover lost parcels and say the team changes the address (both approved by the user); file names no longer read aloud | pending | |

Both remaining failures in run 2 filled a gap in the store's pages, so the fix went into the
pages rather than into a third prompt change tuned to these 50 questions. No run invented a
number. Run 2 says "pata nahi" more often than run 1, including on two questions the pages
answer (COD availability, home delivery in India). That is the safe direction, at some cost to
helpfulness.
