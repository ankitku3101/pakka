"""PLAN 1.4 Done when: an LLM-proposed write is blocked when policy denies it or the caller
hasn't confirmed. The LLM is a scripted fake; the gate, tools and DB logging are real.
PLAN 1.5 Done when: the primary LLM dies mid-call and the graph continues; a restarted
process resumes a thread from the Postgres checkpointer."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_core.outputs import ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver

from pakka.contracts.order import Fulfillment, Order
from pakka.graphs.f1_order_help.brain import ChatBrain
from pakka.graphs.f1_order_help.graph import build_graph, postgres_checkpointer
from pakka.graphs.f1_order_help.state import Understanding
from pakka.knowledge.index import EMBED_DIM, Chunk, build_index
from pakka.settings import DbSettings
from pakka.stores.orders import LocalOrderStore
from pakka.tools import tickets
from pakka.tools.run import ToolContext

NOW = datetime(2026, 12, 20, 6, tzinfo=UTC)


def order(number: str, delivered: datetime) -> Order:
    return Order(
        id=f"gid://shopify/Order/{number}",
        number=number,
        created_at=datetime(2026, 11, 1, tzinfo=UTC),
        phone="+919000001234",
        financial_status="PAID",
        fulfillment_status="FULFILLED",
        fulfillments=[Fulfillment(status="DELIVERED", delivered_at=delivered)],
        total_paise=49900,
    )


RECENT = order("1001", datetime(2026, 12, 17, tzinfo=UTC))  # return window open
OLD = order("1002", datetime(2026, 11, 20, tzinfo=UTC))  # window closed

STATUS_1001 = Understanding(
    intent="order_status", order_number="1001", phone_last4="1234"
)
STATUS_1002 = Understanding(
    intent="order_status", order_number="1002", phone_last4="1234"
)
RETURN = Understanding(intent="return", return_reason="Wrong size")
HAAN = Understanding(intent="other", caller_said="haan")
REFUND_QUESTION = Understanding(
    intent="question", question="When will I get my refund?"
)


def axis(i: int) -> list[float]:
    return [1.0 if j == i else 0.0 for j in range(EMBED_DIM)]


NAA = Understanding(intent="other", caller_said="naa")


class ScriptedBrain:
    """Plays the LLM: returns the next scripted Understanding, and records the facts it got."""

    def __init__(self, *turns: Understanding) -> None:
        self.turns = list(turns)
        self.facts: list[dict[str, Any]] = []

    def understand(self, messages: Sequence[AnyMessage]) -> Understanding:
        return self.turns.pop(0)

    def reply(self, messages: Sequence[AnyMessage], facts: str) -> str:
        self.facts.append(json.loads(facts))
        return "ok"


class Call:
    def __init__(self, tx: psycopg.Connection, *turns: Understanding) -> None:
        row = tx.execute(
            "INSERT INTO calls (flow) VALUES ('f1_order_help') RETURNING id"
        ).fetchone()
        assert row is not None
        self.store = LocalOrderStore([RECENT, OLD])
        self.ctx = ToolContext(
            store=self.store,
            conn=tx,
            call_id=row[0],
            embed_query=lambda q: axis(0),
            now=lambda: NOW,
        )
        self.brain = ScriptedBrain(*turns)
        self.graph = build_graph(self.brain, InMemorySaver())
        self.config: Any = {"configurable": {"thread_id": str(self.ctx.call_id)}}

    def say(self, text: str) -> str:
        out = self.graph.invoke(
            {"messages": [HumanMessage(text)]}, self.config, context=self.ctx
        )
        last = out["messages"][-1]
        assert isinstance(last, AIMessage)
        return last.text

    def rows(self, sql: str) -> list[tuple[Any, ...]]:
        return self.ctx.conn.execute(sql, (self.ctx.call_id,)).fetchall()

    def tools_run(self) -> list[str]:
        return [
            r[0]
            for r in self.rows(
                "SELECT name FROM tool_calls WHERE call_id = %s ORDER BY id"
            )
        ]

    def decisions(self) -> list[tuple[Any, ...]]:
        return self.rows(
            "SELECT action, allowed, reasons FROM policy_decisions WHERE call_id = %s ORDER BY id"
        )

    def tickets(self) -> list[tuple[Any, ...]]:
        return self.rows("SELECT reason FROM tickets WHERE call_id = %s")


def test_status_verifies_the_caller(tx: psycopg.Connection) -> None:
    call = Call(tx, STATUS_1001)
    call.say("mera order 1001, last 4 digits 1234")
    assert call.graph.get_state(call.config).values["verified_number"] == "1001"
    assert call.brain.facts[0]["result"]["number"] == "1001"
    assert call.tools_run() == ["get_order_status"]


def test_write_waits_for_haan(tx: psycopg.Connection) -> None:
    call = Call(tx, STATUS_1001, RETURN, HAAN)
    call.say("order 1001, 1234")
    read_back = call.say("return karna hai, size galat hai")
    assert (
        read_back
        == "Order 1001 ke liye return request banaun? Reason: Wrong size. Haan ya naa?"
    )
    assert call.store.orders[RECENT.id].tags == []  # nothing written before "haan"
    assert "create_return_request" not in call.tools_run()
    call.say("haan")
    assert call.store.orders[RECENT.id].tags == ["pakka:return-requested"]
    assert call.tools_run() == ["get_order_status", "create_return_request"]


def test_naa_cancels_and_a_later_haan_runs_nothing(tx: psycopg.Connection) -> None:
    call = Call(tx, STATUS_1001, RETURN, NAA, HAAN)
    call.say("order 1001, 1234")
    call.say("return karna hai")
    call.say("naa")
    call.say("haan")
    assert call.store.orders[RECENT.id].tags == []
    assert call.tools_run() == ["get_order_status"]


def test_policy_denial_blocks_the_write_and_escalates(tx: psycopg.Connection) -> None:
    call = Call(tx, STATUS_1002, RETURN, HAAN)
    call.say("order 1002, 1234")
    call.say("return karna hai")
    call.say("haan")  # a "haan" can't push a denied write through
    assert call.store.orders[OLD.id].tags == []
    assert "create_return_request" not in call.tools_run()
    assert (
        "create_return_request",
        False,
        ["caller_verified", "return_window_closed"],
    ) in (call.decisions())
    assert call.tickets() == [("out_of_policy",)]
    assert call.brain.facts[1]["decision"]["reasons"] == [
        "caller_verified",
        "return_window_closed",
    ]


def test_unverified_caller_cannot_write(tx: psycopg.Connection) -> None:
    call = Call(tx, Understanding(intent="return", order_number="1001"), HAAN)
    call.say("order 1001 return karna hai")
    call.say("haan")
    assert call.store.orders[RECENT.id].tags == []
    assert call.tools_run() == []
    assert call.decisions()[0] == (
        "create_return_request",
        False,
        ["caller_not_verified"],
    )


def test_verified_for_one_order_cannot_write_another(tx: psycopg.Connection) -> None:
    other = Understanding(intent="return", order_number="1002", return_reason="x")
    call = Call(tx, STATUS_1001, other, HAAN)
    call.say("order 1001, 1234")
    call.say("1002 return karna hai")
    call.say("haan")
    assert call.store.orders[OLD.id].tags == []
    assert call.tools_run() == ["get_order_status"]


@pytest.mark.parametrize(
    ("turns", "reason"),
    [
        ((Understanding(intent="other", asked_for_human=True),) * 2, "asked_for_human"),
        ((Understanding(intent="other", caller_angry=True),) * 2, "caller_angry"),
        ((Understanding(intent="other", unsure=True),) * 3, "unsure_twice"),
    ],
)
def test_escalates_once_per_call(
    tx: psycopg.Connection, turns: tuple[Understanding, ...], reason: str
) -> None:
    call = Call(tx, *turns)
    for _ in turns:
        call.say("...")
    assert call.tickets() == [(reason,)]


def test_angry_haan_escalates_and_the_reply_is_not_told_the_write_was_allowed(
    tx: psycopg.Connection,
) -> None:
    angry_haan = Understanding(intent="other", caller_said="haan", caller_angry=True)
    call = Call(tx, STATUS_1001, RETURN, angry_haan)
    call.say("order 1001, 1234")
    call.say("return karna hai")
    call.say("haan! kitni der lagaoge")
    assert call.store.orders[RECENT.id].tags == []  # escalation replaces the write
    assert call.tickets() == [("caller_angry",)]
    assert call.brain.facts[-1]["decision"] == {
        "allowed": False,
        "reasons": ["caller_angry"],
    }
    assert ("agent_may_continue", False, ["caller_angry"]) in call.decisions()


def test_a_failed_ticket_is_retried_on_the_next_trigger(
    tx: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = tickets.escalate_to_human
    attempts = 0

    def fails_once(*args: Any) -> Any:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ConnectionError("db hiccup")
        return real(*args)

    monkeypatch.setattr(tickets, "escalate_to_human", fails_once)
    human = Understanding(intent="other", asked_for_human=True)
    call = Call(tx, human, human)
    call.say("insaan se baat karao")
    call.say("insaan se baat karao")
    assert call.tickets() == [("asked_for_human",)]


class StoreGoesDown(LocalOrderStore):
    down = False

    def get_order(self, number: str) -> Order | None:
        if self.down:
            raise ConnectionError("Shopify timed out")
        return super().get_order(number)


def test_a_store_outage_in_the_gate_refuses_without_ending_the_call(
    tx: psycopg.Connection,
) -> None:
    call = Call(tx, STATUS_1001, RETURN)
    store = StoreGoesDown([RECENT, OLD])
    call.store = store
    call.ctx = ToolContext(
        store=store,
        conn=tx,
        call_id=call.ctx.call_id,
        embed_query=call.ctx.embed_query,
        now=lambda: NOW,
    )
    call.say("order 1001, 1234")
    store.down = True
    assert call.say("return karna hai") == "ok"  # the caller still gets a reply
    assert call.brain.facts[-1]["decision"]["reasons"] == [
        "caller_verified",
        "order_lookup_failed",
    ]
    assert call.tickets() == []  # an outage is not "out of policy"


class FakeChatModel(GenericFakeChatModel):
    """Answers from `messages`; raises once `dead`. Structured output comes as a tool call."""

    dead: bool = False

    def bind_tools(self, *args: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, *args: Any, **kwargs: Any) -> ChatResult:
        if self.dead:
            raise TimeoutError("primary timed out")
        return super()._generate(*args, **kwargs)


def understood(u: Understanding) -> AIMessage:
    return AIMessage(
        "", tool_calls=[{"name": "Understanding", "args": u.model_dump(), "id": "1"}]
    )


def test_fallback_takes_over_when_the_primary_dies_mid_call(
    tx: psycopg.Connection,
) -> None:
    primary = FakeChatModel(messages=iter([understood(STATUS_1001), AIMessage("p")]))
    fallback = FakeChatModel(
        messages=iter([understood(RETURN), understood(HAAN), AIMessage("f")])
    )
    call = Call(tx)
    call.graph = build_graph(ChatBrain(primary, fallback), InMemorySaver())
    assert call.say("order 1001, 1234") == "p"
    primary.dead = True
    assert call.say("return karna hai").startswith("Order 1001 ke liye return")
    assert call.say("haan") == "f"
    assert call.store.orders[RECENT.id].tags == ["pakka:return-requested"]


def test_a_restarted_process_resumes_the_thread(tx: psycopg.Connection) -> None:
    url = DbSettings().database_url
    call = Call(tx, STATUS_1001, RETURN, HAAN)
    try:
        with psycopg.connect(url, autocommit=True) as conn:
            call.graph = build_graph(call.brain, postgres_checkpointer(conn))
            call.say("order 1001, 1234")
            call.say("return karna hai")
        # the new "process" shares nothing with the old one but the thread id
        with psycopg.connect(url, autocommit=True) as conn:
            call.graph = build_graph(call.brain, postgres_checkpointer(conn))
            call.say("haan")
        assert call.store.orders[RECENT.id].tags == ["pakka:return-requested"]
    finally:
        with PostgresSaver.from_conn_string(url) as saver:
            saver.delete_thread(str(call.ctx.call_id))


@pytest.fixture
def knowledge(tx: psycopg.Connection) -> None:
    """Refunds sits on the axis Call's fake embedder returns; Pickup is orthogonal to it."""
    chunks = {
        "Refunds": Chunk("returns.md", "Refunds", "Refunds take 5-7 working days."),
        "Pickup": Chunk("returns.md", "Pickup", "The courier picks it up."),
    }
    vectors = {"Refunds": axis(0), "Pickup": axis(1)}
    build_index(
        tx,
        list(chunks.values()),
        lambda texts: [vectors[t.split("\n")[0]] for t in texts],
    )


@pytest.mark.usefixtures("knowledge")
def test_a_question_is_answered_from_close_passages_only(
    tx: psycopg.Connection,
) -> None:
    call = Call(tx, REFUND_QUESTION)
    call.say("refund kab aayega?")
    assert call.tools_run() == ["search_knowledge"]
    assert call.decisions() == [("search_knowledge", True, ["no_order_involved"])]
    passages = call.brain.facts[0]["result"]["passages"]
    assert [(p["source"], p["title"]) for p in passages] == [("returns.md", "Refunds")]


@pytest.mark.usefixtures("knowledge")
def test_no_close_passage_gives_the_reply_nothing_to_answer_from(
    tx: psycopg.Connection,
) -> None:
    call = Call(tx, REFUND_QUESTION)
    call.ctx = ToolContext(
        store=call.store,
        conn=tx,
        call_id=call.ctx.call_id,
        embed_query=lambda q: axis(2),  # orthogonal to every chunk
        now=lambda: NOW,
    )
    call.say("Dubai deliver karte ho?")
    assert call.brain.facts[0]["result"] == {"passages": []}


@pytest.mark.usefixtures("knowledge")
def test_a_question_without_the_rewritten_field_searches_the_callers_words(
    tx: psycopg.Connection,
) -> None:
    call = Call(tx, Understanding(intent="question"))
    call.say("refund kab aayega?")
    args = tx.execute(
        "SELECT args FROM tool_calls WHERE call_id = %s", (call.ctx.call_id,)
    ).fetchone()
    assert args == ({"question": "refund kab aayega?"},)
