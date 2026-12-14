"""Measure real retrieval and answers for a synthetic PDF with repeated running text."""
import argparse
import json
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from study import ai, auth, db, indexing
from study.api import app


QUESTION = "What is the prescribed data split in ML-101?"
SPLIT = "The prescribed data split is 70% training, 15% validation, and 15% test."
FOOTER = "StudyPilot synthetic test material | ML-101"
SOURCE = "ML-101 Synthetic Course.pdf"
EVIDENCE_PAGE = "Page 4"


def sample_pdf():
    with pymupdf.open() as pdf:
        for number in range(1, 8):
            page = pdf.new_page(width=595, height=842)
            page.insert_text((40, 28), "Machine Learning Course Notes")
            text = {
                1: "Linear regression models the relationship between a response and feature variables.",
                2: "Standardization rescales feature columns before some learning algorithms are fitted.",
                3: "The objective is estimated with a loss function and adjusted during optimization.",
                4: SPLIT,
                5: "Regularization discourages some parameter settings and can improve generalization.",
                6: "A classifier can be evaluated using a confusion matrix and class-level precision.",
                7: "Learning curves compare error under different amounts of observed examples.",
            }[number]
            page.insert_text((40, 210), text)
            # Most pages repeat the same running footer.
            if number != 4:
                page.insert_text((40, 803), FOOTER)
            page.insert_text((280, 825), f"Page {number} of 7")
        return pdf.tobytes()


def probe():
    with TestClient(app) as client:
        demo = client.post("/api/session/demo")
        demo.raise_for_status()
        cookie = demo.cookies[auth.COOKIE]
        created = client.post("/api/courses", json={"name": "ML-101 PDF regression"})
        created.raise_for_status()
        course = created.json()["id"]
        response = client.post(f"/api/courses/{course}/documents",
                               files={"files": (SOURCE, sample_pdf(), "application/pdf")})
        response.raise_for_status()
        assert response.json()["documents"], response.json()
        if indexing.enabled():
            assert indexing.run_one(response.json()["documents"][0]["id"])

        with db.connection() as conn:
            actor = db.one(conn, "SELECT user_id FROM sessions WHERE digest=?", (auth.token_digest(cookie),))["user_id"]
            auth.set_actor(conn, actor)
            entries = []
            for strategy in ai.STRATEGIES:
                trace = ai.Trace("ML-101 PDF regression")
                ranked, engine = ai.retrieve(conn, course, QUESTION, strategy, trace, k=5)
                result = ai.answer(conn, course, QUESTION, strategy, [], trace, retrieved=(ranked, engine))
                evidence = next((rank for rank, source in enumerate(ranked, 1) if SPLIT in source["text"]), None)
                entries.append({"strategy": strategy, "engine": engine, "evidence_rank_at_5": evidence,
                                "footer_passages_at_5": sum(FOOTER in item["text"] for item in ranked),
                                "answer_mode": result["mode"], "answer": result["answer"],
                                "citations": [{"page": item["location"], "contains_split": SPLIT in item["text"]}
                                              for item in result["citations"]],
                                "tokens": trace.tokens, "trace": trace.steps})
    return {"question": QUESTION, "expected_quotation": SPLIT, "expected_page": EVIDENCE_PAGE,
            "fixture": "Synthetic reproduction of the reported query. The original PDF was not supplied.",
            "chat_model": ai.CHAT_MODEL if ai.API_KEY else None,
            "embedding_model": ai.EMBEDDING_MODEL if ai.API_KEY else None, "results": entries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(probe(), ensure_ascii=False, indent=2) + "\n")
