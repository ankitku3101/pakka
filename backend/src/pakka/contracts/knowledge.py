from pydantic import BaseModel


class Passage(BaseModel):
    """A knowledge chunk returned by hybrid search."""

    source: str  # named in answers, e.g. "returns.md", "product: Bag"
    title: str
    content: str
    # reciprocal rank fusion of full-text and vector ranks; higher is better. Rank-based
    # only: the nearest vector always scores, so this alone can't say "not relevant".
    score: float
