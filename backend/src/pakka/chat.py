"""`make chat`: talk to the F1 graph in the terminal, with the real LLMs and the dev store.

Each run is a new call: a `calls` row whose id is the LangGraph thread id. Empty line quits.
"""

from typing import Any

import psycopg
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage

from pakka.graphs.f1_order_help.graph import (
    build_graph,
    chat_brain,
    postgres_checkpointer,
)
from pakka.graphs.f1_order_help.prompts import GREETING
from pakka.knowledge.index import embedder
from pakka.settings import Settings
from pakka.stores.shopify import ShopifyOrderStore
from pakka.tools.run import ToolContext


def main() -> None:
    s = Settings()
    store = ShopifyOrderStore(
        s.shopify_store_domain,
        s.shopify_client_id,
        s.shopify_client_secret.get_secret_value(),
    )
    # two connections: the checkpointer saves on a background thread while tools run
    with (
        psycopg.connect(s.database_url, autocommit=True) as conn,
        psycopg.connect(s.database_url, autocommit=True) as checkpoints,
    ):
        row = conn.execute(
            "INSERT INTO calls (flow) VALUES ('f1_order_help') RETURNING id"
        ).fetchone()
        assert row is not None
        ctx = ToolContext(
            store=store, conn=conn, call_id=row[0], embed_query=embedder(s).embed_query
        )
        graph = build_graph(chat_brain(s), postgres_checkpointer(checkpoints))
        config: Any = {"configurable": {"thread_id": str(ctx.call_id)}}
        print(f"call {ctx.call_id} (empty line quits)\npakka> {GREETING}")
        # saved with the first turn, so the LLM knows it already introduced itself
        opening: list[AnyMessage] = [AIMessage(GREETING)]
        try:
            while text := input("you> ").strip():
                out = graph.invoke(
                    {"messages": [*opening, HumanMessage(text)]}, config, context=ctx
                )
                opening = []
                print(f"pakka> {out['messages'][-1].text}")
        except (EOFError, KeyboardInterrupt):
            print()


if __name__ == "__main__":
    main()
