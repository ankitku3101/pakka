from typing import Any

import pytest

from pakka.knowledge.index import (
    POLICIES,
    Chunk,
    chunk_markdown,
    product_chunks,
)
from pakka.stores.shopify import ShopifyOrderStore


def test_one_chunk_per_heading_and_empty_sections_dropped() -> None:
    text = "# Returns\nIntro.\n\n## Window\n7 days.\nMore.\n\n## Empty\n\n### How?\nCall us.\n"
    assert chunk_markdown("returns.md", text) == [
        Chunk("returns.md", "Returns", "Intro."),
        Chunk("returns.md", "Window", "7 days.\nMore."),
        Chunk("returns.md", "How?", "Call us."),
    ]


def test_text_before_first_heading_is_an_error() -> None:
    with pytest.raises(ValueError, match="before the first heading"):
        chunk_markdown("x.md", "stray\n# Title\nbody\n")


def test_every_policy_page_chunks() -> None:
    pages = sorted(POLICIES.glob("*.md"))
    assert pages, f"no policy pages in {POLICIES}"
    for page in pages:
        assert chunk_markdown(page.name, page.read_text(encoding="utf-8")), page.name


def test_products_without_a_description_are_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = ShopifyOrderStore("shop.example", "id", "secret")
    nodes: list[dict[str, Any]] = [
        {"title": "Kurta", "description": " Cotton kurta. "},
        {"title": "Gift card", "description": "  "},
    ]
    monkeypatch.setattr(
        store, "graphql", lambda query, variables: {"products": {"nodes": nodes}}
    )
    assert product_chunks(store) == [Chunk("product: Kurta", "Kurta", "Cotton kurta.")]
