"""F1 order help: understand -> propose -> policy gate -> confirm | execute -> respond.

The LLM (Brain) only reads and phrases. The gate in policy/ decides; only execute runs tools.
"""

from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from pakka.graphs.f1_order_help import nodes
from pakka.graphs.f1_order_help.brain import Brain
from pakka.graphs.f1_order_help.state import F1State
from pakka.policy.gate import after_gate, gate
from pakka.tools.run import ToolContext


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
