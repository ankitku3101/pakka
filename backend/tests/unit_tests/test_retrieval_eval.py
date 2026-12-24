from pathlib import Path

import pytest

from pakka.evals.retrieval import (
    QUESTIONS,
    Question,
    first_hit,
    load,
    recall_and_mrr,
    unknown_answers,
)
from pakka.knowledge.index import POLICIES, chunk_markdown

KNOWN = {"returns.md / Refunds", "faq.md / When will I get my refund?"}


def test_load_splits_answers_and_keeps_unanswered_questions(tmp_path: Path) -> None:
    path = tmp_path / "q.csv"
    path.write_bytes(
        "\ufeffquestion,answers\n"  # BOM, as Excel writes it
        '"refund kab aayega?","returns.md / Refunds; faq.md / When will I get my refund?"\n'
        "kya aap Dubai bhejte ho?,\n"
        "COD milega?\n".encode()  # no trailing comma
    )
    assert load(path) == [
        Question("refund kab aayega?", frozenset(KNOWN)),
        Question("kya aap Dubai bhejte ho?", frozenset()),
        Question("COD milega?", frozenset()),
    ]


def test_unknown_answers_are_listed() -> None:
    questions = [Question("refund?", frozenset({"returns.md / Refund", *KNOWN}))]
    assert unknown_answers(questions, KNOWN) == ["returns.md / Refund"]


def test_the_committed_question_file_names_real_passages() -> None:
    # product answers need the DB; make eval-rag checks those
    known = {
        f"{c.source} / {c.title}"
        for page in POLICIES.glob("*.md")
        for c in chunk_markdown(page.name, page.read_text(encoding="utf-8"))
    }
    questions = load(QUESTIONS)
    assert [
        a for a in unknown_answers(questions, known) if not a.startswith("product: ")
    ] == []


def test_first_hit_is_one_based_and_none_when_missing() -> None:
    answers = frozenset({"b"})
    assert first_hit(["a", "b", "b"], answers) == 2
    assert first_hit(["a", "c"], answers) is None


def test_recall_and_mrr() -> None:
    # hits at rank 1 and 4, one miss: recall 2/3, MRR (1 + 1/4 + 0) / 3
    recall, mrr = recall_and_mrr([1, 4, None])
    assert recall == pytest.approx(2 / 3)
    assert mrr == pytest.approx(1.25 / 3)
