from pydantic import BaseModel


class Passage(BaseModel):
    """A knowledge chunk returned by search."""

    source: str  # named in answers, e.g. "returns.md", "product: Bag"
    title: str
    content: str
    # reciprocal rank fusion of full-text and vector ranks; higher is better. Rank-based
    # only: the nearest vector always scores, so this alone can't say "not relevant".
    score: float
    # cosine similarity to the question, 1 = same meaning; None if only full-text found it
    similarity: float | None


class KnowledgeResult(BaseModel):
    """search_knowledge's result. Empty: nothing close enough, so the agent says it doesn't know."""

    passages: list[Passage]
