from collections.abc import Sequence
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, SystemMessage

from pakka.graphs.f1_order_help import prompts
from pakka.graphs.f1_order_help.state import Understanding


class Brain(Protocol):
    """The graph's only LLM calls. Both return data or text; neither can run a tool."""

    def understand(self, messages: Sequence[AnyMessage]) -> Understanding: ...

    def reply(self, messages: Sequence[AnyMessage], facts: str) -> str: ...


class ChatBrain:
    def __init__(self, model: BaseChatModel) -> None:
        self.model = model
        self.reader = model.with_structured_output(Understanding)

    def understand(self, messages: Sequence[AnyMessage]) -> Understanding:
        read = self.reader.invoke([SystemMessage(prompts.UNDERSTAND), *messages])
        return Understanding.model_validate(read)

    def reply(self, messages: Sequence[AnyMessage], facts: str) -> str:
        prompt = SystemMessage(prompts.REPLY.format(facts=facts))
        return self.model.invoke([prompt, *messages]).text
