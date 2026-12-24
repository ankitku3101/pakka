"""`make eval-rag`: recall@5 and MRR of full-text only, vector only and hybrid search on
real questions in eval-data/retrieval.csv (PLAN 2.3).

CSV columns: question, answers, source_url (where the question was asked). `answers` lists
the correct passages as "source / title", separated by ";". Leave it empty when the store's
pages don't answer the question: such questions are not scored here (they are for
"pata nahi", PLAN 2.4).
"""

import csv
import sys
from functools import cache
from pathlib import Path
from typing import NamedTuple

import psycopg

from pakka.knowledge.index import embedder
from pakka.knowledge.search import MODES, Mode, search
from pakka.settings import Settings

QUESTIONS = Path(__file__).resolve().parents[3] / "eval-data" / "retrieval.csv"
K = 5


class Question(NamedTuple):
    text: str
    answers: frozenset[str]  # "source / title" of each correct passage


def load(path: Path) -> list[Question]:
    # utf-8-sig: Excel's "CSV UTF-8" starts the file with a BOM
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [
            Question(
                row["question"].strip(),
                frozenset(
                    a.strip() for a in (row["answers"] or "").split(";") if a.strip()
                ),
            )
            for row in csv.DictReader(f)
        ]


def unknown_answers(questions: list[Question], known: set[str]) -> list[str]:
    return sorted({a for q in questions for a in q.answers} - known)


def first_hit(labels: list[str], answers: frozenset[str]) -> int | None:
    """1-based rank of the first correct passage, None if none is in the list."""
    return next((i for i, label in enumerate(labels, 1) if label in answers), None)


def recall_and_mrr(ranks: list[int | None]) -> tuple[float, float]:
    """From each question's first_hit in its top K: share with a hit, mean of 1/rank.

    "Recall@K" here means at least one correct passage in the top K (a hit rate).
    """
    return (
        sum(r is not None for r in ranks) / len(ranks),
        sum(1 / r for r in ranks if r is not None) / len(ranks),
    )


def main() -> None:
    s = Settings()
    with psycopg.connect(s.database_url) as conn:
        known = {
            f"{src} / {title}"
            for src, title in conn.execute("SELECT source, title FROM kb_chunks")
        }
        if not known:
            sys.exit("kb_chunks is empty: run make index first")
        questions = load(QUESTIONS)
        # a typo'd answer would quietly lower the score
        if unknown := unknown_answers(questions, known):
            valid = "\n".join(sorted(known))
            sys.exit(f"answers not in the index: {unknown}\nValid answers:\n{valid}")
        scored = [q for q in questions if q.answers]
        if not scored:
            sys.exit(f"no questions with answers yet in {QUESTIONS}")
        embed_query = cache(embedder(s).embed_query)  # one API call per question
        ranks: dict[Mode, list[int | None]] = {mode: [] for mode in MODES}
        for q in scored:
            for mode in MODES:
                found = search(conn, q.text, embed_query, k=K, mode=mode)
                labels = [f"{p.source} / {p.title}" for p in found]
                ranks[mode].append(first_hit(labels, q.answers))
    unanswered = len(questions) - len(scored)
    print(
        f"{len(scored)} questions scored; {unanswered} not answered by the store's pages\n"
    )
    print(f"| Search | recall@{K} | MRR |\n|---|---|---|")
    for mode, mode_ranks in ranks.items():
        recall, mrr = recall_and_mrr(mode_ranks)
        print(f"| {mode} | {recall:.2f} | {mrr:.2f} |", flush=True)


if __name__ == "__main__":
    main()
