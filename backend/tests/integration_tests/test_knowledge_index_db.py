import psycopg
import pytest

from pakka.knowledge.index import EMBED_DIM, Chunk, build_index

CHUNKS = [
    Chunk("returns.md", "Return window", "Returns are accepted within 7 days."),
    Chunk("product: Kurta", "Kurta", "Cotton kurta."),
]


def fake_embed(texts: list[str]) -> list[list[float]]:
    return [[float(i + 1)] * EMBED_DIM for i in range(len(texts))]


def test_rebuild_replaces_every_row(tx: psycopg.Connection) -> None:
    assert build_index(tx, CHUNKS, fake_embed) == 2
    assert build_index(tx, CHUNKS[:1], fake_embed) == 1
    rows = tx.execute(
        "SELECT source, title, content, vector_dims(embedding) FROM kb_chunks"
    ).fetchall()
    assert rows == [(*CHUNKS[0], EMBED_DIM)]


def test_full_text_finds_stemmed_words(tx: psycopg.Connection) -> None:
    build_index(tx, CHUNKS, fake_embed)
    hits = tx.execute(
        "SELECT source FROM kb_chunks WHERE tsv @@ plainto_tsquery('english', 'return')"
    ).fetchall()
    assert hits == [("returns.md",)]


def test_failed_embedding_keeps_the_old_index(tx: psycopg.Connection) -> None:
    build_index(tx, CHUNKS, fake_embed)

    def broken(texts: list[str]) -> list[list[float]]:
        raise RuntimeError("embedding API down")

    with pytest.raises(RuntimeError):
        build_index(tx, CHUNKS[:1], broken)
    assert tx.execute("SELECT count(*) FROM kb_chunks").fetchone() == (2,)
