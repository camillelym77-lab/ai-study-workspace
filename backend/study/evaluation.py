from collections import Counter
from math import ceil, log2
from hashlib import sha256
import os
from datetime import date, timedelta
from statistics import mean
from time import perf_counter

from . import ai, db, learning


def retrieval_metrics(ranked, expected, k=5):
    expected = set(expected)
    seen = set(ranked[:k])
    return {
        "recall_at_5": len(seen & expected) / len(expected),
        "precision_at_5": len(set(ranked[:k]) & expected) / k,
        "mrr": next((1 / rank for rank, item in enumerate(ranked[:k], 1) if item in expected), 0),
        "ndcg_at_5": (sum(1 / log2(rank + 1) for rank, item in enumerate(ranked[:k], 1) if item in expected)
                      / sum(1 / log2(rank + 1) for rank in range(1, min(k, len(expected)) + 1))),
    }


def run_benchmark(conn, course_id, cases, use_provider):
    trace = ai.Trace("Benchmark")
    corpus = ai.indexed_chunks(conn, course_id)
    provenance = {
        "dataset_sha256": sha256(db.encode(cases).encode()).hexdigest(),
        "corpus_sha256": sha256(db.encode([(row["document"], row["location"], row["text"]) for row in corpus]).encode()).hexdigest(),
        "code_commit": os.getenv("STUDY_RELEASE_SHA"),
        "generation_model": ai.CHAT_MODEL if use_provider else None,
        "embedding_model": ai.EMBEDDING_MODEL if use_provider else None,
    }
    started = perf_counter()
    for case in cases:
        unknown = set(case["documents"]) - {
            document["name"] for document in db.many(
                conn, "SELECT name FROM documents WHERE course_id=?", (course_id,))
        }
        if unknown:
            raise ValueError("Benchmark labels reference sources missing from this course: " + ", ".join(sorted(unknown)))
    reports = []
    for strategy in ai.STRATEGIES:
        details = []
        metrics = []
        costs = []
        total_tokens = {key: 0 for key in trace.tokens}
        for case in cases:
            clock = perf_counter()
            item_trace = ai.Trace("Benchmark case")
            ranked, engine = ai.retrieve(conn, course_id, case["question"], strategy, trace=item_trace, k=5,
                                         use_provider=use_provider)
            response = ai.answer(conn, course_id, case["question"], strategy, [], item_trace,
                                 use_provider=use_provider, retrieved=(ranked, engine))
            found = list(dict.fromkeys(item["document"] for item in ranked))
            citations = list(dict.fromkeys(item["document"] for item in response["citations"]))
            expected = set(case["documents"])
            supported = response["mode"] != "insufficient"
            reference_terms = [term.casefold() for term in case.get("answer_terms", [])]
            answer_relevance = (sum(term in response["answer"].casefold() for term in reference_terms) /
                                len(reference_terms)) if reference_terms else None
            row = {"question": case["question"], "expected": sorted(expected), "retrieved": found,
                   "cited": citations, "answer": response["answer"], "mode": response["mode"],
                   "ms": round((perf_counter() - clock) * 1000, 2),
                   "citation_label_precision": len(set(citations) & expected) / len(citations) if citations else None,
                   "reference_term_coverage": answer_relevance,
                   "answerability_correct": supported == bool(expected)}
            if expected:
                metrics.append(retrieval_metrics(found, expected))
            for key in total_tokens:
                total_tokens[key] += item_trace.tokens[key]
            if item_trace.cost() is not None:
                costs.append(item_trace.cost())
            for key, value in item_trace.tokens.items():
                trace.tokens[key] += value
            details.append(row)
        values = [row["citation_label_precision"] for row in details if row["citation_label_precision"] is not None]
        term_values = [row["reference_term_coverage"] for row in details if row["reference_term_coverage"] is not None]
        refusal_cases = [row for row in details if not row["expected"]]
        summary = {key: round(mean(row[key] for row in metrics), 4) if metrics else None
                   for key in ("recall_at_5", "precision_at_5", "mrr", "ndcg_at_5")}
        elapsed = sorted(row["ms"] for row in details)
        summary.update(
            mode_counts=dict(Counter(row["mode"] for row in details)),
            citation_label_precision=round(mean(values), 4) if values else None,
            reference_term_coverage=round(mean(term_values), 4) if term_values else None,
            answerability_accuracy=round(mean(row["answerability_correct"] for row in details), 4),
            refusal_accuracy=round(mean(row["answerability_correct"] for row in refusal_cases), 4) if refusal_cases else None,
            average_ms=round(mean(elapsed), 2),
            p95_ms=elapsed[max(0, ceil(0.95 * len(elapsed)) - 1)],
            tokens=total_tokens,
            estimated_cost_usd=round(sum(costs), 8) if costs else None,
            mean_estimated_cost_per_case_usd=round(sum(costs) / len(elapsed), 8) if costs else None,
        )
        reports.append({"strategy": strategy, "engine": engine, "metrics": summary, "cases": details})
    today = date.today()
    deadline = (today + timedelta(days=3)).isoformat()
    agent_started = perf_counter()
    agent_trace = ai.Trace("Agent benchmark")
    plan = learning.build_plan(conn, course_id, "Review prerequisites and prepare for a short exam",
                               today.isoformat(), deadline, 35, agent_trace, use_provider=use_provider)
    checks = {
        "uses_course_time_budget": all(task["minutes"] <= 35 for task in plan["tasks"]),
        "respects_deadline": all(task["day"] < deadline for task in plan["tasks"]),
        "has_tasks": bool(plan["tasks"]),
        "validation_passed": plan["validation"]["valid"],
        "approval_gate_reached": agent_trace.steps[-1]["status"] == "awaiting_approval",
        "trace_contains_tool_results": any(step["name"] == "retrieve_documents" and step["status"] == "completed"
                                           for step in agent_trace.steps),
    }
    agent = {"checks": checks, "draft_mode": plan["mode"], "approval_exercised": False, "passing_rate": round(mean(checks.values()), 4),
             "ms": round((perf_counter() - agent_started) * 1000, 2), "tokens": agent_trace.tokens,
             "estimated_cost_usd": agent_trace.cost()}
    for key, value in agent_trace.tokens.items():
        trace.tokens[key] += value
    result = {"questions": len(cases), "reports": reports, "agent": agent,
              "source_labels": "Document-level reference labels. Citation precision measures label agreement; review claims separately.",
              "provider_enabled": use_provider, "provenance": provenance,
              "environment": os.getenv("STUDY_EVALUATION_ENVIRONMENT", "local")}
    trace.step("Run retrieval and answer benchmark", started, inputs={"cases": len(cases)},
               output={"strategies": len(reports), "agent_checks": len(checks)})
    result["trace_id"] = trace.save(conn, course_id)
    return result
