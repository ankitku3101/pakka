import psycopg
import pytest

from pakka.knowledge import search as search_module
from pakka.knowledge.index import EMBED_DIM, Chunk, build_index
from pakka.knowledge.search import RRF_K, search


def axis(*hot: int) -> list[float]:
    return [1.0 if i in hot else 0.0 for i in range(EMBED_DIM)]


# Hand-made vectors so both ranks are known. The query vector is axis(1), so the vector
# order is Delivery (same axis), Refunds (half on it), Pickup (orthogonal).
CHUNKS = {
    "Refunds": (Chunk("returns.md", "Refunds", "We refund within days."), axis(0, 1)),
    "Delivery": (Chunk("shipping.md", "Delivery", "Parcels arrive soon."), axis(1)),
    "Pickup": (Chunk("returns.md", "Pickup", "Courier collects it."), axis(2)),
}


def rrf(*ranks: int) -> float:
    return round(sum(1 / (RRF_K + r) for r in ranks), 9)


@pytest.fixture
def indexed(tx: psycopg.Connection) -> psycopg.Connection:
    vectors = {f"{c.title}\n{c.content}": v for c, v in CHUNKS.values()}
    build_index(
        tx, [c for c, _ in CHUNKS.values()], lambda ts: [vectors[t] for t in ts]
    )
    return tx


def test_text_match_lifts_a_vector_runner_up(indexed: psycopg.Connection) -> None:
    passages = search(indexed, "refund kab aayega", lambda q: axis(1))
    got = [(p.source, p.title, round(p.score, 9)) for p in passages]
    # Refunds: full-text 1st + vector 2nd; Delivery: vector 1st only; Pickup: vector 3rd
    assert got == [
        ("returns.md", "Refunds", rrf(1, 2)),
        ("shipping.md", "Delivery", rrf(1)),
        ("returns.md", "Pickup", rrf(3)),
    ]
    assert passages[0].content == "We refund within days."


@pytest.mark.parametrize("query", ["kab aayega", "the"])  # no word hits; only stopwords
def test_no_full_text_hit_falls_back_to_vector_order(
    indexed: psycopg.Connection, query: str
) -> None:
    passages = search(indexed, query, lambda q: axis(1))
    assert [(p.title, round(p.score, 9)) for p in passages] == [
        ("Delivery", rrf(1)),
        ("Refunds", rrf(2)),
        ("Pickup", rrf(3)),
    ]


def test_k_limits_the_results(indexed: psycopg.Connection) -> None:
    assert len(search(indexed, "refund", lambda q: axis(1), k=1)) == 1


def test_a_full_text_only_hit_is_kept(
    indexed: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    # one candidate per list: Refunds is only in full-text, Delivery only in vector
    monkeypatch.setattr(search_module, "CANDIDATES", 1)
    passages = search(indexed, "refund", lambda q: axis(1))
    assert [(p.title, round(p.score, 9)) for p in passages] == [
        ("Refunds", rrf(1)),
        ("Delivery", rrf(1)),
    ]


def test_single_modes_rank_by_one_list_only(indexed: psycopg.Connection) -> None:
    fts = search(indexed, "refund kab aayega", lambda q: axis(1), mode="fts")
    assert [(p.title, round(p.score, 9)) for p in fts] == [("Refunds", rrf(1))]
    vector = search(indexed, "refund kab aayega", lambda q: axis(1), mode="vector")
    assert [p.title for p in vector] == ["Delivery", "Refunds", "Pickup"]
