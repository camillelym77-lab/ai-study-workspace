"""Reproduce the frozen passage-level bilingual benchmark with local model endpoints."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4

from study import ai, db, documents, evaluation
from study.api import insert_course, insert_document

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("dataset", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--commit", required=True)
parser.add_argument("--split", choices=("development", "validation", "all"), default="all")
args = parser.parse_args()
spec = json.loads(args.dataset.read_bytes())
assert ai.API_KEY and ai.EMBEDDING_MODEL == "nomic-embed-text-v1.5" and ai.CHAT_MODEL == "qwen3-0.6b-q4"
db.initialize()
with db.connection() as conn:
    owner = db.uid()
    db.run(conn, "INSERT INTO users VALUES (?,NULL,NULL,0,60,?)", (owner, db.now()))
    course = insert_course(conn, owner, "Bilingual evaluation")
    for name, text in spec["corpus"].items():
        data = text.encode()
        mime, passages = documents.extract(name, data)
        insert_document(conn, course, name, mime, data, passages)
    chunks = ai.indexed_chunks(conn, course)
    for item, vector in zip(chunks, ai.embeddings([row["text"] for row in chunks]), strict=True):
        db.run(conn, "UPDATE chunks SET embedding_model=?, embedding_json=? WHERE id=?",
               (ai.EMBEDDING_MODEL, db.encode(vector), item["id"]))
    results = {}
    for strategy in ai.STRATEGIES:
        rows = []
        for case in spec["cases"]:
            if args.split not in {"all", case["split"]}:
                continue
            trace = ai.Trace("Frozen bilingual evaluation")
            started = perf_counter()
            hits, engine = ai.retrieve(conn, course, case["question"], strategy, trace, k=5)
            response = ai.answer(conn, course, case["question"], strategy, [], trace, retrieved=(hits, engine))
            ranked = [(item["document"], item["location"]) for item in hits]
            cited = [(item["document"], item["location"]) for item in response["citations"]]
            expected = [tuple(ref) for ref in case["references"]]
            refused = response["mode"] == "insufficient"
            answer = response["answer"].casefold()
            matched = bool(case["terms"]) and all(any(term.casefold() in answer for term in alternatives)
                                                   for alternatives in case["terms"])
            errors = []
            if expected and set(expected) - set(ranked):
                errors.append("retrieval_miss")
            if expected and refused:
                errors.append("false_refusal")
            elif not expected and not refused:
                errors.append("false_accept")
            elif expected and not matched:
                errors.append("reference_term_mismatch")
            if cited and set(cited) - set(expected):
                errors.append("citation_label_mismatch")
            rows.append({"id": case["id"], "split": case["split"], "question": case["question"],
                         "reference": case["answer"], "expected_passages": expected, "ranked": ranked, "cited": cited,
                         "answer": response["answer"], "mode": response["mode"], "actual_engine": engine,
                         "retrieval": evaluation.retrieval_metrics(ranked, expected) if expected else None,
                         "correct_refusal": refused if not expected else None,
                         "false_refusal": refused if expected else None,
                         "reference_term_match": matched if expected else None,
                         "citation_label_precision": sum(ref in expected for ref in cited) / len(cited) if cited else None,
                         "independent_human_grade": None, "errors": errors,
                         "trace_steps": [{key: item[key] for key in ("name", "status")} for item in trace.steps],
                         "tokens": trace.tokens, "estimated_cost_usd": trace.cost(),
                         "latency_ms": round((perf_counter() - started) * 1000, 2)})
        by_split = {}
        for split in sorted({row["split"] for row in rows}):
            group = [row for row in rows if row["split"] == split]

            def average(values):
                values = [v for v in values if v is not None]
                return round(mean(values), 4) if values else None

            retrieval = [row["retrieval"] for row in group if row["retrieval"]]
            by_split[split] = {"cases": len(group), "answerable": len(retrieval),
                               **{key: average([row[key] for row in retrieval])
                                  for key in ("recall_at_5", "precision_at_5", "mrr", "ndcg_at_5")},
                               **{key: average([row[key] for row in group])
                                  for key in ("correct_refusal", "false_refusal", "reference_term_match",
                                              "citation_label_precision", "latency_ms")},
                               "actual_cost_usd": None,
                               "tokens": {key: sum(row["tokens"][key] for row in group) for key in trace.tokens},
                               "errors": dict(Counter(err for row in group for err in row["errors"]))}
        results[strategy] = {"summary": by_split, "cases": rows}
output = {"run_id": uuid4().hex, "code_commit": args.commit, "dataset_version": spec["version"],
          "dataset_sha256": sha256(args.dataset.read_bytes()).hexdigest(),
          "generation_model": ai.CHAT_MODEL, "embedding_model": ai.EMBEDDING_MODEL, "k": 5,
          "temperature": 0, "context_passages": 3, "author_labels": spec["labels"],
          "answer_correctness": "Reference-term match proxy. Faithfulness and independent human citation support ungraded.",
          "cost": "Local CPU inference. API billing and energy cost were not measured.", "results": results}
args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
