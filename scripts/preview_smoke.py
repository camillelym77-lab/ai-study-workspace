"""Check a deployed StudyPilot V2 through its frontend origin using anonymous sessions."""
import argparse
import json
import os
import re
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from pdf_rag_probe import EVIDENCE_PAGE, QUESTION, SOURCE, SPLIT, sample_pdf


def check(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)
    if not response.is_success:
        raise RuntimeError(f"{method} {path} returned HTTP {response.status_code}")
    return response


def json_request(client, method, path, **kwargs):
    return check(client, method, path, **kwargs).json()


def wait_until_indexed(client, path, document_id):
    until = time.monotonic() + 120
    while time.monotonic() < until:
        workspace = json_request(client, "GET", path)
        source = next(document for document in workspace["documents"] if document["id"] == document_id)
        if source["status"] == "indexed":
            return
        if source["status"] in {"failed", "partial"}:
            raise RuntimeError(f"Synthetic PDF indexing ended as {source['status']}")
        time.sleep(2)
    raise RuntimeError("Synthetic PDF did not index within the 120-second smoke budget")


def verify(client, second_client, expected_embedding, *, require_postgres=True):
    check(client, "GET", "/")
    check(client, "GET", "/showcase")
    ready = json_request(client, "GET", "/api/ready")
    health = json_request(client, "GET", "/api/health")
    assert ready["status"] == "ready" and health["model_configured"]
    if require_postgres:
        assert health["database"] == "postgres+pgvector" and health["storage"] == "supabase"

    json_request(client, "POST", "/api/session/demo")
    course = json_request(client, "POST", "/api/courses", json={"name": "Synthetic PDF deployment smoke"})
    path = f"/api/courses/{course['id']}"
    original = sample_pdf()
    upload = json_request(client, "POST", path + "/documents", files={"files": (SOURCE, original, "application/pdf")})
    [document] = upload["documents"]
    wait_until_indexed(client, path, document["id"])
    original_path = f"{path}/documents/{document['id']}/original"
    assert check(client, "GET", original_path).content == original
    json_request(second_client, "POST", "/api/session/demo")
    assert second_client.get(original_path).status_code == 404

    answer = json_request(client, "POST", path + "/ask", json={"question": QUESTION, "strategy": "hybrid"})["result"]
    assert answer["mode"] == "llm" and answer["engine"] == expected_embedding
    expected_ratios = ((70, "train(?:ing)?"), (15, "validation"), (15, "test(?:ing)?"))
    for value, label in expected_ratios:
        assert re.search(rf"{value}\s*%\s*(?:for\s+)?{label}|{label}\s*:?\s*{value}\s*%", answer["answer"], re.I)
    assert any(source["document"] == SOURCE and source["location"] == EVIDENCE_PAGE and SPLIT in source["text"]
               for source in answer["citations"])

    today = date.today()
    plan = json_request(client, "POST", path + "/plans", json={
        "goal": "Find the data split in my course sources and plan two study sessions", "start": today.isoformat(),
        "deadline": (today + timedelta(days=3)).isoformat(), "minutes_per_day": 30,
    })
    assert plan["payload"]["mode"] == "llm"
    assert not json_request(client, "GET", path)["tasks"]
    decision = f"{path}/plans/{plan['id']}/decision"
    check(client, "POST", decision, json={"action": "approve"})
    tasks = json_request(client, "GET", path)["tasks"]
    assert tasks and client.post(decision, json={"action": "approve"}).status_code == 409
    check(client, "PATCH", f"{path}/tasks/{tasks[0]['id']}", json={"done": True})
    check(client, "PUT", path + "/profile", json={"goal": "Review learning evidence", "minutes_per_day": 15})
    workspace = json_request(client, "GET", path)
    assert workspace["profile"]["minutes_per_day"] == 15 and workspace["recommendation"]

    benchmark = json_request(client, "POST", path + "/benchmarks", json={"cases": [
        {"question": QUESTION, "documents": [SOURCE], "answer_terms": ["70%", "15%"]},
        {"question": "Who won the 2006 FIFA World Cup?", "documents": []},
    ]})["payload"]
    assert not benchmark["provider_enabled"] and len(benchmark["reports"]) == 4
    traces = json_request(client, "GET", path + "/traces")
    steps = [step for entry in traces for step in entry["payload"]["steps"]]
    assert any(step["name"] == "Model tool request" and step["status"] == "validated" for step in steps)
    assert any(step["name"] == "retrieve_documents" and step["status"] == "completed" for step in steps)
    assert any(step["name"] == "Resume approval checkpoint" and step["status"] == "completed" for step in steps)
    rag_trace = next(entry["payload"] for entry in traces if entry["id"] == answer["trace_id"])
    assert rag_trace["tokens"]["output"] > 0 and rag_trace["tokens"]["embedding"] > 0
    check(client, "DELETE", path + "/memory?scope=profile")
    assert json_request(client, "GET", path)["profile"] == {}
    assert json_request(client, "GET", original_path.rsplit("/", 1)[0])["passages"]

    return {"database": health["database"], "storage": health["storage"], "answer": answer["answer"],
            "citation_page": EVIDENCE_PAGE, "embedding_engine": answer["engine"], "rag_tokens": rag_trace["tokens"],
            "approval_task_count": len(tasks), "provider_tool_validated": True, "tenant_isolation": True,
            "adaptive_recommendation": True, "profile_memory_cleared": True,
            "benchmark_strategies": [report["strategy"] for report in benchmark["reports"]],
            "benchmark_provider_enabled": benchmark["provider_enabled"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--embedding-model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    url = urlsplit(options.origin)
    if url.scheme != "https" or not url.hostname or url.username or url.path not in {"", "/"} or url.query or url.fragment:
        parser.error("Use the deployed HTTPS frontend origin without a path, query, or credentials")
    bypass = os.getenv("STUDY_VERCEL_AUTOMATION_BYPASS")
    headers = {"x-vercel-protection-bypass": bypass} if bypass else {}
    # The header is sent only to this exact origin. Do not follow redirect responses.
    with (httpx.Client(base_url=options.origin, headers=headers, timeout=120) as client,
          httpx.Client(base_url=options.origin, headers=headers, timeout=120) as second_client):
        result = verify(client, second_client, options.embedding_model)
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
