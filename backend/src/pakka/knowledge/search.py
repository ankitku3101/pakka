"""Hybrid search over kb_chunks: full-text and vector ranks fused with RRF.

Try it: python -m pakka.knowledge.search "refund kab aayega"
"""

import sys
from collections.abc import Callable
from typing import Literal

import psycopg
from psycopg.rows import class_row

from pakka.contracts.knowledge import Passage
from pakka.knowledge.index import embedder
from pakka.settings import Settings

RRF_K = 60  # the usual constant from the RRF paper; damps the gap between top ranks
CANDIDATES = 20  # taken from each list before fusing
# weight of (full-text, vector) in the fused score; single modes are for the eval (PLAN 2.3)
Mode = Literal["hybrid", "fts", "vector"]
MODES: dict[Mode, tuple[int, int]] = {"hybrid": (1, 1), "fts": (1, 0), "vector": (0, 1)}

# Full-text ORs the query's words: Hinglish words ("kab", "aayega") match nothing, so AND
# would almost always return zero hits. A chunk missing from one list scores 0 for it.
SEARCH_SQL = """
WITH q AS (
    SELECT replace(plainto_tsquery('english', %(query)s)::text, '&', '|')::tsquery AS tsq
),
fts AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, q.tsq) DESC, id) AS r
    FROM kb_chunks, q WHERE tsv @@ q.tsq
    ORDER BY r LIMIT %(n)s
),
nearest AS (
    SELECT id, embedding <=> %(vector)s::vector AS distance
    FROM kb_chunks ORDER BY distance LIMIT %(n)s
),
vec AS (SELECT id, distance, row_number() OVER (ORDER BY distance, id) AS r FROM nearest),
fused AS (
    SELECT id, %(w_fts)s * coalesce(1.0 / (%(rrf_k)s + fts.r), 0)
             + %(w_vec)s * coalesce(1.0 / (%(rrf_k)s + vec.r), 0) AS score,
           1 - vec.distance AS similarity
    FROM fts FULL JOIN vec USING (id)
)
SELECT c.source, c.title, c.content, fused.score, fused.similarity
FROM fused JOIN kb_chunks c USING (id)
WHERE fused.score > 0  -- a single mode drops the other list's rows
ORDER BY fused.score DESC, c.id
LIMIT %(k)s
"""


def search(
    conn: psycopg.Connection,
    query: str,
    embed_query: Callable[[str], list[float]],
    k: int = 5,
    mode: Mode = "hybrid",
) -> list[Passage]:
    w_fts, w_vec = MODES[mode]
    params = {
        "query": query,
        "vector": str(embed_query(query)),
        "n": CANDIDATES,
        "rrf_k": RRF_K,
        "k": k,
        "w_fts": w_fts,
        "w_vec": w_vec,
    }
    with conn.cursor(row_factory=class_row(Passage)) as cur:
        return cur.execute(SEARCH_SQL, params).fetchall()


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit('usage: python -m pakka.knowledge.search "<question>"')
    s = Settings()
    with psycopg.connect(s.database_url) as conn:
        passages = search(conn, " ".join(sys.argv[1:]), embedder(s).embed_query)
    for p in passages:
        print(f"{p.score:.4f}  {p.source} / {p.title}", flush=True)


if __name__ == "__main__":
    main()
