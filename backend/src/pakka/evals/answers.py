"""`make eval-answers`: the real search and reply step on every question in
eval-data/retrieval.csv, written to eval-results/answers.jsonl for the faithfulness review
(PLAN 2.4: no invented policies; questions the pages don't answer get "pata nahi").

Calls the F1 respond node directly, so it is one LLM call per question (two if the grounding
check makes it regenerate); routing questions to search is covered by the graph tests.
Paced for Groq's free tier (10 requests and 8K tokens a minute, 100 requests a day). A rerun
skips questions already in the file, so a run stopped by a rate limit can be resumed.
"""

import json
import sys
import time
from pathlib import Path

import psycopg
from langchain_core.messages import HumanMessage

from pakka.contracts.policy import Decision, Proposal
from pakka.contracts.tools import QuestionArgs
from pakka.evals.retrieval import QUESTIONS, load
from pakka.graphs.f1_order_help.graph import chat_brain
from pakka.graphs.f1_order_help.nodes import respond
from pakka.graphs.f1_order_help.prompts import SAFE_REPLY
from pakka.graphs.f1_order_help.state import F1State
from pakka.knowledge.index import embedder
from pakka.settings import Settings
from pakka.tools.knowledge import search_knowledge

RESULTS = Path(__file__).resolve().parents[3] / "eval-results" / "answers.jsonl"
PACE_S = 15  # between questions; keeps a run under Groq's per-minute limits


def main() -> None:
    s = Settings()
    RESULTS.parent.mkdir(exist_ok=True)
    done = set()
    if RESULTS.exists():
        with RESULTS.open(encoding="utf-8") as f:
            done = {json.loads(line)["question"] for line in f}
    todo = [q for q in load(QUESTIONS) if q.text not in done]
    brain = chat_brain(s)
    embed_query = embedder(s).embed_query
    with (
        psycopg.connect(s.database_url) as conn,
        RESULTS.open("a", encoding="utf-8") as out,
    ):
        # an empty index would make every reply "pata nahi" and the run look perfect
        if conn.execute("SELECT count(*) FROM kb_chunks").fetchone() == (0,):
            sys.exit("kb_chunks is empty: run make index first")
        for i, q in enumerate(todo, 1):
            found = search_knowledge(conn, embed_query, QuestionArgs(question=q.text))
            state: F1State = {
                "messages": [HumanMessage(q.text)],
                "proposal": Proposal(
                    tool="search_knowledge", args={"question": q.text}
                ),
                "decision": Decision(allowed=True, reasons=["no_order_involved"]),
                "result": found.model_dump(mode="json"),
            }
            reply = respond(state, brain)["messages"][0].text
            row = {
                "question": q.text,
                "expected": sorted(q.answers),
                "passages": [
                    {
                        "label": f"{p.source} / {p.title}",
                        "similarity": round(p.similarity or 0, 3),
                        "content": p.content,
                    }
                    for p in found.passages
                ],
                "reply": reply,
                "safe_reply": reply == SAFE_REPLY,  # failed the grounding check twice
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()  # a crash keeps every finished row
            print(f"{len(done) + i}/{len(done) + len(todo)}", flush=True)
            if i < len(todo):
                time.sleep(PACE_S)


if __name__ == "__main__":
    main()
