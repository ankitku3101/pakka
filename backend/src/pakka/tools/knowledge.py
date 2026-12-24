from collections.abc import Callable

import psycopg

from pakka.contracts.knowledge import KnowledgeResult
from pakka.contracts.tools import QuestionArgs
from pakka.knowledge.search import search

# Below this, a passage is too far from the question to answer it. Set just under the lowest
# similarity of a correct passage on the 50 eval questions (0.628, docs/decisions.md). The
# answered and unanswered questions overlap above it, so this only drops off-topic questions;
# the reply prompt says "pata nahi" when the kept passages don't answer.
MIN_SIMILARITY = 0.62


def search_knowledge(
    conn: psycopg.Connection,
    embed_query: Callable[[str], list[float]],
    args: QuestionArgs,
) -> KnowledgeResult:
    # vector only: it beat full-text and hybrid on the eval set (docs/decisions.md)
    found = search(conn, args.question, embed_query, mode="vector")
    return KnowledgeResult(
        passages=[p for p in found if (p.similarity or 0) >= MIN_SIMILARITY]
    )
