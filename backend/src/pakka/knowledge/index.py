"""`make index`: rebuild the knowledge index from docs/policies/ and the dev store's products.

Run: python -m pakka.knowledge.index
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import psycopg
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from pakka.settings import Settings
from pakka.stores.shopify import ShopifyOrderStore

# shortcut: read from a repo checkout, not the Docker image; fine while `make index` runs locally
POLICIES = Path(__file__).resolve().parents[4] / "docs" / "policies"
EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768  # must match kb_chunks.embedding
# shortcut: first 100 active products, no paging; the dev store has far fewer
PRODUCTS_QUERY = 'query { products(first: 100, query: "status:active") { nodes { title description } } }'

Embed = Callable[[list[str]], list[list[float]]]


class Chunk(NamedTuple):
    source: str  # named in answers
    title: str
    content: str


def chunk_markdown(source: str, text: str) -> list[Chunk]:
    """One chunk per heading (#, ## or ###) with the text under it."""
    # the extra "\n" lets a heading on the last line match too
    parts = re.split(r"^#{1,3} +(.+)\n", text + "\n", flags=re.MULTILINE)
    if parts[0].strip():
        raise ValueError(f"{source}: text before the first heading would be lost")
    return [
        Chunk(source, heading.strip(), body.strip())
        for heading, body in zip(parts[1::2], parts[2::2], strict=True)
        if body.strip()
    ]


def product_chunks(store: ShopifyOrderStore) -> list[Chunk]:
    nodes = store.graphql(PRODUCTS_QUERY, {})["products"]["nodes"]
    return [
        Chunk(f"product: {n['title']}", n["title"], n["description"].strip())
        for n in nodes
        if n["description"].strip()
    ]


def build_index(conn: psycopg.Connection, chunks: list[Chunk], embed: Embed) -> int:
    """Replace every row of kb_chunks. Embeds first, so a failed call keeps the old index."""
    vectors = embed([f"{c.title}\n{c.content}" for c in chunks])
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM kb_chunks")
        cur.executemany(
            "INSERT INTO kb_chunks (source, title, content, embedding)"
            " VALUES (%s, %s, %s, %s::vector)",
            [(*c, str(v)) for c, v in zip(chunks, vectors, strict=True)],
        )
    return len(chunks)


def embedder(s: Settings) -> GoogleGenerativeAIEmbeddings:
    """Indexing and search must use the same model and size."""
    return GoogleGenerativeAIEmbeddings(
        model=EMBED_MODEL,
        google_api_key=s.gemini_api_key,
        output_dimensionality=EMBED_DIM,
    )


def main() -> None:
    s = Settings()
    store = ShopifyOrderStore(
        s.shopify_store_domain,
        s.shopify_client_id,
        s.shopify_client_secret.get_secret_value(),
    )
    chunks = [
        chunk
        for path in sorted(POLICIES.glob("*.md"))
        for chunk in chunk_markdown(path.name, path.read_text(encoding="utf-8"))
    ] + product_chunks(store)
    with psycopg.connect(s.database_url) as conn:
        count = build_index(conn, chunks, embedder(s).embed_documents)
    print(f"indexed {count} chunks", flush=True)


if __name__ == "__main__":
    main()
