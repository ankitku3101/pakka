"""F1 order help: understand -> propose -> policy gate -> confirm | execute -> respond.

The LLM (Brain) only reads and phrases. The gate in policy/ decides; only execute runs tools.
"""

from functools import partial

import psycopg
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from pakka.contracts.policy import Decision, Proposal
from pakka.graphs.f1_order_help import nodes
from pakka.graphs.f1_order_help.brain import Brain, ChatBrain
from pakka.graphs.f1_order_help.state import F1State, Understanding
from pakka.policy.gate import after_gate, gate
from pakka.settings import Settings
from pakka.tools.run import ToolContext

GEMINI_MODEL = "gemini-3.5-flash"
GROQ_MODEL = "openai/gpt-oss-120b"
# a hung model fails over after this long; the primary gets no retries, the fallback is its retry.
# shortcut: a dead primary is retried first on every call (up to 3 calls x 3 s per turn); add a
# circuit breaker if mid-call outages show up in evals
LLM_TIMEOUT_S = 3


def build_graph(
    brain: Brain, checkpointer: BaseCheckpointSaver[str] | None = None
) -> CompiledStateGraph[F1State, ToolContext, F1State, F1State]:
    g = StateGraph(F1State, context_schema=ToolContext)
    g.add_node("understand", partial(nodes.understand, brain=brain))
    g.add_node("propose", nodes.propose)
    g.add_node("gate", gate)
    g.add_node("confirm", nodes.confirm)
    g.add_node("execute", nodes.execute)
    g.add_node("respond", partial(nodes.respond, brain=brain))
    g.add_edge(START, "understand")
    g.add_edge("understand", "propose")
    g.add_edge("propose", "gate")
    g.add_conditional_edges("gate", after_gate, ["confirm", "execute", "respond"])
    g.add_edge("confirm", END)
    g.add_edge("execute", "respond")
    g.add_edge("respond", END)
    return g.compile(checkpointer=checkpointer)


def postgres_checkpointer(conn: psycopg.Connection) -> PostgresSaver:
    """Checkpoints in Postgres (thread = call id). `conn`: autocommit, and not the
    ToolContext one; checkpoints are saved on a background thread while tools run.

    Our state types are allow-listed: LangGraph will refuse to load unlisted types, and a
    stored "pending" proposal that fails to load would make "haan" do nothing.
    """
    serde = JsonPlusSerializer(
        allowed_msgpack_modules=[Understanding, Proposal, Decision]
    )
    # its cursors set dict_row themselves, so a plain connection works despite the annotation
    return PostgresSaver(conn, serde=serde)  # type: ignore[arg-type]


def chat_brain(s: Settings) -> ChatBrain:
    # Groq first: Gemini's free tier rate-limits harder
    primary = ChatGroq(
        model_name=GROQ_MODEL,
        api_key=s.groq_api_key,
        request_timeout=LLM_TIMEOUT_S,
        max_retries=0,
    )
    fallback = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=s.gemini_api_key,
        timeout=LLM_TIMEOUT_S,
        max_retries=1,  # 1 = no retries on Google; 0 means its default of 5
    )
    return ChatBrain(primary, fallback)


def make_graph() -> CompiledStateGraph[F1State, ToolContext, F1State, F1State]:
    """LangGraph Studio's entry point (`make studio`, langgraph.json)."""
    return build_graph(chat_brain(Settings()))
