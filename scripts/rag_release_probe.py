from pathlib import Path
import json, sys
from fastapi.testclient import TestClient
from study import ai, auth, db, indexing
from study.api import app
from study.demo import DOCUMENTS

questions = [
    ("Quote the source sentence that explains what hybrid search combines.", "Retrieval & Grounding.txt"),
    ("What does a human approval checkpoint do?", "Agents & Learning.txt"),
    ("Who won the 2006 FIFA World Cup?", None),
    ("Quote the result that proves hybrid search guarantees perfect recall.", None),
]
cases = []
with TestClient(app) as client:
    response=client.post("/api/session/demo")
    response.raise_for_status()
    cookie = response.cookies[auth.COOKIE]
    path=client.get("/api/courses").json()[0]["id"]
    for _ in DOCUMENTS:
        assert indexing.run_one()
    with db.connection() as conn:
        actor=db.one(conn,"SELECT user_id FROM sessions WHERE digest=?",(auth.token_digest(cookie),))["user_id"]
        auth.set_actor(conn,actor)
        for strategy in ai.STRATEGIES:
            for question, label in questions:
                trace=ai.Trace("Release RAG repro")
                ranked, engine=ai.retrieve(conn,path,question,strategy,trace)
                answer=ai.answer(conn,path,question,strategy,[],trace,retrieved=(ranked,engine))
                cases.append({"strategy":strategy,"question":question,"expected":label,
                              "top_passages":[{"source":s["document"],"score":s["score"]} for s in ranked],
                              "mode":answer["mode"],"cited":[s["document"] for s in answer["citations"]],
                              "answer":answer["answer"],"steps":trace.steps})
output=Path(sys.argv[1]); output.write_text(json.dumps(cases,indent=2,ensure_ascii=False)+"\n")
for case in cases: print(case["strategy"],case["question"][:22],case["mode"],[(s["name"],s["status"]) for s in case["steps"] if s["status"] not in {"completed","extractive","llm"}])
