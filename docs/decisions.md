# Decisions and measured numbers

## Retrieval: full-text vs vector vs hybrid (PLAN 2.3, 24 Dec 2026)

**Set:** 50 real shopper questions from public question titles on Quora (47), TechEnclave,
DesiDime and the Shopify Community forum (1 each). PLAN said "ask friends". The user chose
public forum questions instead, because a first AI-written set was rejected as not real. The
text is as the asker wrote it. On Quora that is the wording kept in the URL, because the page
title rewrites "How do I" to "How to". Each row in `backend/eval-data/retrieval.csv` keeps its
source URL, and question pages don't show who asked.

Each question is labelled with every passage in the knowledge index (`make index`: 4 policy
pages and 1 product, 28 chunks) that answers it. 10 questions have no answer in the store's
pages, such as refusing a COD parcel or a damaged-item return. They are kept for "pata nahi"
(PLAN 2.4) and not scored here. 40 are scored.

**Run:** `make eval-rag`. Top 5 per question, same Gemini `gemini-embedding-001` (768-d) query
vector for every mode.

| Search | recall@5 | hits / 40 | MRR |
|---|---|---|---|
| Full-text only | 0.72 | 29 | 0.59 |
| Vector only | 0.90 | 36 | 0.69 |
| Hybrid (RRF, k=60) | 0.80 | 32 | 0.65 |

recall@5 here means at least one correct passage in the top 5 (a hit rate). MRR is the mean of
1/rank of the first correct passage, 0 when none is in the top 5.

**Reading:** on this set, vector search alone beats hybrid, by 4 of 40 questions. The likely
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
- **Small index.** 28 chunks, so a top-5 hit is easier than it would be on a larger store.

**Decision:** pending. Options for 2.4: use vector only, weight full-text lower in RRF, or use
AND full-text that falls back to OR. Re-run this table after any change.
