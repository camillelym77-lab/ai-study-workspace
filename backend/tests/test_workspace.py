import io
import shutil
from datetime import date, timedelta

import pymupdf
import pytest
from docx import Document as WordDocument
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches

from scripts.pdf_rag_probe import EVIDENCE_PAGE, FOOTER, QUESTION, SOURCE, SPLIT, sample_pdf
from study import ai, auth, db, documents
from study.api import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "POSTGRES", False)
    monkeypatch.setattr(ai, "API_KEY", "")
    monkeypatch.setattr(auth, "SUPABASE_AUTH", False)
    monkeypatch.setattr(auth, "SUPABASE_STORAGE", False)
    with TestClient(app) as client:
        yield client


def open_demo(client):
    response = client.post("/api/session/demo")
    assert response.status_code == 201
    assert response.json()["remaining"] == 60
    [course] = client.get("/api/courses").json()
    return f"/api/courses/{course['id']}"


def test_upload_chat_citation_and_refusal(client):
    path = open_demo(client)
    notes = b"Carbon sequestration in salt marshes traps organic matter within wetland sediments."
    upload = client.post(f"{path}/documents", files={
        "files": ("Coastal ecosystems.txt", notes, "text/plain"),
    })
    assert upload.status_code == 201
    [file] = upload.json()["documents"]
    answer = client.post(f"{path}/ask", json={"question": "How do salt marshes sequester organic carbon?"})
    assert answer.status_code == 200
    result = answer.json()["result"]
    assert result["mode"] == "extractive"
    assert any(source["document"] == file["name"] and "wetland sediments" in source["text"]
               for source in result["citations"])
    document = client.get(f"{path}/documents/{file['id']}/original")
    assert document.content == notes
    assert "Coastal%20ecosystems.txt" in document.headers["Content-Disposition"]
    unrelated = client.post(f"{path}/ask", json={"question": "Who won the 2006 FIFA World Cup?"})
    assert unrelated.json()["result"]["mode"] == "insufficient"
    assert client.get(f"{path}/traces").json()[0]["payload"]["steps"]


def test_pdf_regression_and_reindex_existing_upload(client):
    path = open_demo(client)
    pdf = sample_pdf()
    uploaded = client.post(path + "/documents", files={"files": (SOURCE, pdf, "application/pdf")})
    assert uploaded.status_code == 201
    [document] = uploaded.json()["documents"]
    item = path + "/documents/" + document["id"]
    original_chunks = client.get(item).json()["passages"]
    assert len(original_chunks) == 7 and all(FOOTER not in row["text"] for row in original_chunks)
    with db.connection() as conn:
        db.run(conn, "UPDATE chunks SET text=? WHERE document_id=? AND location<>?",
               (FOOTER, document["id"], EVIDENCE_PAGE))
    with TestClient(app) as other:
        open_demo(other)
        assert other.post(item + "/reindex").status_code == 404
    assert client.post(item + "/reindex").status_code == 202
    assert client.get(item + "/original").content == pdf
    rebuilt = client.get(item).json()["passages"]
    assert all(FOOTER not in row["text"] for row in rebuilt)
    assert rebuilt[3] == original_chunks[3]
    for strategy in ai.STRATEGIES:
        response = client.post(path + "/ask", json={"question": QUESTION, "strategy": strategy})
        assert response.status_code == 200
        result = response.json()["result"]
        assert result["mode"] == "extractive" and result["answer"] == SPLIT + " [1]"
        assert [(source["document"], source["location"], source["number"]) for source in result["citations"]] == [
            (SOURCE, EVIDENCE_PAGE, 1)
        ]


def test_pdf_filter_keeps_repeated_body_and_unique_margin_text():
    label = "Repeated course definition"
    with pymupdf.open() as pdf:
        for number in range(1, 4):
            page = pdf.new_page(height=842)
            page.insert_text((30, 25), label)
            page.insert_text((30, 180), label)
            page.insert_text((30, 805), f"Distinct note for this page: appendix {number}.")
            page.insert_text((270, 823), f"Page {number} of 3")
        pdf_data = pdf.tobytes()
    _, chunks = documents.extract("definitions.pdf", pdf_data)
    for number, (location, text) in enumerate(chunks, 1):
        assert location == f"Page {number}"
        assert text.count(label) == 1
        assert f"appendix {number}." in text
        assert f"Page {number} of 3" not in text


def test_scanned_pdf_filters_repeated_ocr_margins():
    if not shutil.which("tesseract"):
        pytest.skip("Install Tesseract to exercise the scanned PDF layout")
    with pymupdf.open() as pdf:
        for content in ("Training uses one part of the dataset.", "Evaluation uses separate examples."):
            picture = Image.new("RGB", (800, 1100), "white")
            draw = ImageDraw.Draw(picture)
            font = ImageFont.load_default(size=31)
            draw.text((45, 300), content, font=font, fill="black")
            draw.text((45, 1040), "Repeated course footer", font=font, fill="black")
            stream = io.BytesIO()
            picture.save(stream, format="PNG")
            page = pdf.new_page(width=560, height=770)
            page.insert_image(page.rect, stream=stream.getvalue())
        raw = pdf.tobytes()
    _, chunks = documents.extract("scanned.pdf", raw)
    assert [location for location, _ in chunks] == ["Page 1", "Page 2"]
    assert "Training uses" in chunks[0][1] and "Evaluation uses" in chunks[1][1]
    assert all("Repeated course footer" not in text for _, text in chunks)


def test_retrieval_deduplicates_legacy_passages_and_keeps_unique_evidence(client):
    path = open_demo(client)
    course = path.rsplit("/", 1)[-1]
    with db.connection() as conn:
        for name, count in (("First ML-101 PDF", 22), ("Second ML-101 PDF", 1)):
            document_id = db.uid()
            db.run(conn, "INSERT INTO documents (id,course_id,name,mime,original,created) VALUES (?,?,?,?,?,?)",
                   (document_id, course, name, "application/pdf", b"fixture", db.now()))
            for position in range(1, count + 1):
                db.run(conn, "INSERT INTO chunks (id,document_id,location,position,text) VALUES (?,?,?,?,?)",
                       (db.uid(), document_id, f"Page {position}", position, FOOTER))
            if count > 1:
                db.run(conn, "INSERT INTO chunks (id,document_id,location,position,text) VALUES (?,?,?,?,?)",
                       (db.uid(), document_id, EVIDENCE_PAGE, count + 1, SPLIT))
        for strategy in ai.STRATEGIES:
            ranked, _ = ai.retrieve(conn, course, QUESTION, strategy, k=5)
            assert sum(row["text"] == FOOTER for row in ranked) <= 1
            assert any(row["text"] == SPLIT for row in ranked)
    result = client.post(path + "/ask", json={"question": "What is the grading policy for ML-101?"}).json()["result"]
    assert FOOTER not in result["answer"]


@pytest.mark.parametrize(("answer", "mode"), [
    ("ML-101 uses 70% training, 15% validation, and 15% test [1].", "llm"),
    ("ML-101 uses 101% training, 15% validation, and 15% test [1].", "insufficient"),
    ("ML-102 uses 70% training, 15% validation, and 15% test [1].", "insufficient"),
])
def test_pdf_citation_can_validate_course_code_from_source_name(client, monkeypatch, answer, mode):
    open_demo(client)
    course = client.post("/api/courses", json={"name": "Synthetic PDF"}).json()["id"]
    path = f"/api/courses/{course}"
    assert client.post(path + "/documents", files={"files": (SOURCE, sample_pdf(), "application/pdf")}).status_code == 201
    monkeypatch.setattr(ai, "API_KEY", "mock-provider-for-citation-validation")
    monkeypatch.setattr(ai, "provider_dense", lambda *args: None)
    monkeypatch.setattr(ai, "chat_json", lambda *args: {"supported": True, "answer": answer, "citations": [1]})
    result = client.post(path + "/ask", json={"question": QUESTION}).json()["result"]
    assert result["mode"] == mode
    if mode == "llm":
        assert result["citations"][0]["location"] == EVIDENCE_PAGE


def test_demo_and_account_isolation(client):
    demo_path = open_demo(client)
    with TestClient(app) as other:
        second_demo = open_demo(other)
        assert second_demo != demo_path
        assert other.get(demo_path).status_code == 404
    assert client.delete("/api/session").status_code == 204
    assert client.get(demo_path).status_code == 401
    credentials = {"email": "learner@example.com", "password": "a-real-test-password"}
    assert client.post("/api/session/signup", json=credentials).status_code == 201
    assert client.get("/api/courses").json() == []
    course = client.post("/api/courses", json={"name": "Data Structures"}).json()
    assert client.get(f"/api/courses/{course['id']}").status_code == 200
    assert client.delete("/api/session").status_code == 204
    assert client.post("/api/session/login", json=credentials).status_code == 200
    assert client.get(demo_path).status_code == 404


def test_plan_validation_approval_progress_and_quiz(client):
    path = open_demo(client)
    profile = {"goal": "Pass AI Product Fundamentals", "weak_topics": ["Hybrid search"], "preference": "Short sessions"}
    assert client.put(f"{path}/profile", json=profile).json()["weak_topics"] == ["Hybrid search"]
    start = date.today()
    payload = {"goal": "Review hybrid search and evaluation", "start": start.isoformat(),
               "deadline": (start + timedelta(days=3)).isoformat(), "minutes_per_day": 25}
    original = client.post(f"{path}/plans", json=payload)
    assert original.status_code == 201, original.text
    plan = original.json()
    assert plan["status"] == "pending"
    assert plan["payload"]["validation"]["maximum_daily_minutes"] <= 25
    assert client.get(path).json()["tasks"] == []
    action_url = f"{path}/plans/{plan['id']}/decision"
    over_budget = [dict(plan["payload"]["tasks"][0], minutes=45)]
    assert client.post(action_url, json={"action": "approve", "tasks": over_budget}).status_code == 422
    edited = plan["payload"]["tasks"]
    edited[0]["title"] = "Review and compare retrieval methods"
    assert client.post(action_url, json={"action": "approve", "tasks": edited}).status_code == 200
    assert client.post(action_url, json={"action": "approve"}).status_code == 409
    tasks = client.get(path).json()["tasks"]
    assert len(tasks) == 3 and tasks[0]["title"] == edited[0]["title"]
    assert client.patch(f"{path}/tasks/{tasks[0]['id']}", json={"done": True}).status_code == 200
    quiz = client.post(f"{path}/quizzes", json={"topic": "Hybrid search"}).json()
    assert quiz["available"] and len(quiz["options"]) == 4 and "answer" not in quiz
    graded = client.post(f"{path}/quizzes/{quiz['id']}/answer", json={"choice": quiz["options"][0]})
    assert graded.status_code == 200
    assert graded.json()["citation"]["document"]
    assert client.get(path).json()["mastery"][0]["attempts"] == 1
    assert client.post(f"{path}/quizzes/{quiz['id']}/answer", json={"choice": quiz["options"][0]}).status_code == 404
    replan = client.post(f"{path}/plans?replan=true", json=payload)
    assert replan.status_code == 201
    assert replan.json()["payload"]["mastery"][0]["attempts"] == 1
    replan_id = replan.json()["id"]
    assert client.post(f"{path}/plans/{replan_id}/decision", json={"action": "approve"}).status_code == 200
    replanned_tasks = client.get(path).json()["tasks"]
    assert len(replanned_tasks) == 4
    assert [task["id"] for task in replanned_tasks if task["done"]] == [tasks[0]["id"]]
    assert {trace["kind"] for trace in client.get(f"{path}/traces").json()} >= {"Replanning", "Learning plan", "Plan approval"}


def test_benchmark_uses_real_case_results(client):
    path = open_demo(client)
    result = client.post(f"{path}/benchmarks", json={})
    assert result.status_code == 201, result.text
    report = result.json()["payload"]
    assert report["questions"] == 30
    assert [row["strategy"] for row in report["reports"]] == ["tfidf", "dense", "hybrid", "hybrid_rerank"]
    assert all(len(row["cases"]) == 30 and 0 < row["metrics"]["recall_at_5"] <= 1
               and row["metrics"]["average_ms"] > 0 for row in report["reports"])
    assert all(report["agent"]["checks"].values())
    export = client.get(f"{path}/benchmarks/{result.json()['id']}/export")
    assert export.status_code == 200
    assert export.json()["payload"]["provenance"]["dataset_sha256"]
    benchmark_id = result.json()["id"]
    review = client.put(f"{path}/benchmarks/{benchmark_id}/grades/tfidf/0",
                        json={"correctness": True, "groundedness": False, "citations": True})
    assert review.status_code == 200
    [benchmark] = client.get(f"{path}/benchmarks").json()
    assert benchmark["id"] == benchmark_id and benchmark["grades"][0]["groundedness"] == 0
    assert client.post(f"{path}/feedback", json={"rating": 4, "note": "Helpful references"}).status_code == 201
    assert client.get(f"{path}/feedback").json()["average"] == 4


def test_model_adapter_produces_numbered_citation(client, monkeypatch):
    path = open_demo(client)
    monkeypatch.setattr(ai, "API_KEY", "synthetic-test-only")

    def fake_request(endpoint, body):
        if endpoint == "embeddings":
            return {"data": [{"index": i, "embedding": [1, 1, 0]} for i in range(len(body["input"]))]}
        assert endpoint == "chat/completions"
        return {"choices": [{"message": {"content": '{"supported":true,"answer":"A passage explains retrieval [1].","citations":[1]}'}}],
                "usage": {"prompt_tokens": 125, "completion_tokens": 16}}

    monkeypatch.setattr(ai, "request_model", fake_request)
    result = client.post(f"{path}/ask", json={"question": "What does the reranker do?"}).json()["result"]
    assert result["mode"] == "llm"
    assert result["citations"][0]["number"] == 1
    trace = client.get(f"{path}/traces").json()[0]
    assert trace["payload"]["tokens"]["input"] == 125


def test_office_and_pdf_text_extraction():
    phrase = "Learning plans require a deadline and a daily budget."
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), phrase)
        _, entries = documents.extract("guide.pdf", pdf.tobytes())
    assert entries == [("Page 1", phrase)]

    docx = WordDocument()
    docx.add_paragraph(phrase)
    buffer = io.BytesIO()
    docx.save(buffer)
    assert documents.extract("guide.docx", buffer.getvalue())[1][0][1] == phrase

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1)).text = phrase
    buffer = io.BytesIO()
    presentation.save(buffer)
    assert documents.extract("guide.pptx", buffer.getvalue())[1] == [("Slide 1", phrase)]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is required for the OCR integration check")
def test_image_and_scanned_pdf_ocr():
    image = Image.new("RGB", (1000, 220), "white")
    draw = ImageDraw.Draw(image)
    draw.text((22, 52), "Study plans need a time budget", fill="black", font=ImageFont.load_default(size=52))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    assert "time budget" in documents.extract("scanned.png", buffer.getvalue())[1][0][1]
    with pymupdf.open() as pdf:
        pdf.new_page().insert_image(pymupdf.Rect(40, 40, 550, 165), stream=buffer.getvalue())
        assert "time budget" in documents.extract("scanned.pdf", pdf.tobytes())[1][0][1]


def test_agent_executes_validated_read_only_tool_calls(client, monkeypatch):
    path = open_demo(client)
    monkeypatch.setattr(ai, "API_KEY", "mock-provider-for-tool-test")
    trace_endpoints = []

    def provider(endpoint, body):
        if endpoint == "embeddings":
            return {"data": [{"index": index, "embedding": [1, 1, 0]}
                             for index in range(len(body["input"]))]}
        trace_endpoints.append(endpoint)
        if "tools" in body:
            return {"choices": [{"message": {"tool_calls": [
                {"function": {"name": "retrieve_documents", "arguments": '{"query":"hybrid search"}'}},
                {"function": {"name": "generate_quiz", "arguments": '{"topic":"Hybrid search"}'}},
            ]}}]}
        return {"choices": [{"message": {"content": '{"tasks":[]}'}}]}

    monkeypatch.setattr(ai, "request_model", provider)
    start = date.today()
    draft = client.post(f"{path}/plans", json={
        "goal": "Prepare for the exam", "start": start.isoformat(),
        "deadline": (start + timedelta(days=2)).isoformat(), "minutes_per_day": 40,
    })
    assert draft.status_code == 201
    assert draft.json()["payload"]["practice_sample"]["question"]
    assert client.get(path).json()["tasks"] == []
    assert trace_endpoints == ["chat/completions", "chat/completions"]
    names = [step["name"] for step in client.get(f"{path}/traces").json()[0]["payload"]["steps"]]
    assert {"generate_quiz", "Planning model fallback", "Human approval"} <= set(names)


def test_provider_benchmark_job_is_persisted(client, monkeypatch):
    from study import evaluation

    assert client.post("/api/session/signup", json={
        "email": "reviewer@example.com", "password": "test-account-password",
    }).status_code == 201
    course = client.post("/api/courses", json={"name": "Evaluation"}).json()
    path = f"/api/courses/{course['id']}"
    monkeypatch.setattr(ai, "API_KEY", "mock-provider-for-job-test")
    monkeypatch.setattr(evaluation, "run_benchmark", lambda conn, course_id, cases, use_provider: {
        "questions": len(cases), "provider_enabled": use_provider,
    })
    response = client.post(f"{path}/benchmarks", json={
        "use_provider": True, "cases": [{"question": "Does this course contain evidence?", "documents": []}],
    })
    assert response.status_code == 202
    [job] = client.get(f"{path}/benchmark-jobs").json()
    [benchmark] = client.get(f"{path}/benchmarks").json()
    assert job["id"] == response.json()["id"]
    assert job["status"] == "complete" and job["benchmark_id"] == benchmark["id"]
    assert benchmark["payload"] == {"questions": 1, "provider_enabled": True}


def test_index_worker_publishes_chunks_only_after_processing(client, monkeypatch):
    from study import db, indexing

    monkeypatch.setenv("STUDY_ASYNC_INGEST", "1")
    response = client.post("/api/session/signup", json={
        "email": "worker-check@example.com", "password": "local-test-password",
    })
    assert response.status_code == 201
    path = "/api/courses/" + client.post("/api/courses", json={"name": "Indexing"}).json()["id"]
    response = client.post(path + "/documents", files={
        "files": ("notes.txt", b"Worker-generated passages are searchable after processing.", "text/plain"),
    })
    item = response.json()["documents"][0]
    assert item["status"] == "queued"
    assert client.get(path).json()["documents"][0]["passages"] == 0
    with db.connection() as conn:
        abandoned = indexing.claim(conn, 100)
        assert abandoned["document_id"] == item["id"]
    assert indexing.run_one()
    indexed = client.get(path).json()["documents"][0]
    assert indexed["status"] == "indexed" and indexed["passages"] == 1
    with db.connection() as conn:
        assert db.one(conn, "SELECT attempts FROM document_index WHERE document_id=?", (item["id"],))["attempts"] == 2
        indexing.fail(conn, abandoned, ValueError("stale worker result"))
    assert client.get(path).json()["documents"][0]["status"] == "indexed"
    assert client.delete(path + "/documents/" + item["id"]).status_code == 204
    assert not indexing.run_one()



def test_clear_learning_memory_is_scoped(client):
    path = open_demo(client)
    assert client.put(path + "/profile", json={"goal": "Review RAG", "preference": "Morning"}).status_code == 200
    assert client.post(path + "/ask", json={"question": "How does hybrid search work?"}).status_code == 200
    assert client.get(path).json()["messages"]
    assert client.delete(path + "/memory").status_code == 204
    workspace = client.get(path).json()
    assert workspace["profile"] == {} and workspace["messages"] == []
    assert workspace["documents"]


def test_durable_benchmark_claim_survives_worker_restart(client, monkeypatch):
    from study import benchmark_worker, db, evaluation

    monkeypatch.setenv("STUDY_ASYNC_INGEST", "1")
    monkeypatch.setattr(ai, "API_KEY", "provider-test-value")
    monkeypatch.setattr(evaluation, "run_benchmark", lambda conn, course, cases, use_provider: {
        "questions": len(cases), "provider_enabled": use_provider,
    })
    assert client.post("/api/session/signup", json={
        "email": "worker-benchmark@example.com", "password": "local-test-password",
    }).status_code == 201
    path = "/api/courses/" + client.post("/api/courses", json={"name": "Benchmark"}).json()["id"]
    queued = client.post(path + "/benchmarks", json={
        "use_provider": True, "cases": [{"question": "What is present in this course?", "documents": []}],
    })
    assert queued.status_code == 202
    with db.connection() as conn:
        job = benchmark_worker.claim(conn, 100)
        assert job["id"] == queued.json()["id"]
    assert benchmark_worker.run_one()
    assert client.get(path + "/benchmark-jobs").json()[0]["status"] == "complete"
    assert len(client.get(path + "/benchmarks").json()) == 1


def test_planning_intent_surfaces_missing_constraints(client, monkeypatch):
    start = date.today()
    path = open_demo(client) + "/planning-intent"
    payload = {"goal": "Study for 30 minutes every day", "start": start.isoformat()}
    local = client.post(path, json=payload).json()
    assert local["deadline"] is None
    assert local["minutes_per_day"] == 30
    monkeypatch.setattr(ai, "API_KEY", "mock-intent-provider")
    monkeypatch.setattr(ai, "chat_json", lambda *args: {
        "deadline": "2099-12-20", "minutes_per_day": 60, "priorities": ["Practice retrieval"],
    })
    result = client.post(path, json=payload).json()
    assert result["deadline"] is None
    assert result["minutes_per_day"] == 30
    assert result["missing"] == ["deadline"]
    assert result["priorities"] == [{"value": "Practice retrieval", "source": "inferred_by_model"}]


def test_answer_with_unmatched_provider_claim_is_refused(client, monkeypatch):
    path = open_demo(client)
    monkeypatch.setattr(ai, "API_KEY", "mock-claim-provider")

    def provider(endpoint, body):
        if endpoint == "embeddings":
            return {"data": [{"index": index, "embedding": [1.0, 0.0]}
                             for index in range(len(body["input"]))]}
        return {"choices": [{"message": {"content": '{"supported":true,"answer":"Brazil [1]","citations":[1]}'}}]}

    monkeypatch.setattr(ai, "request_model", provider)
    response = client.post(path + "/ask", json={"question": "Explain hybrid search"})
    assert response.json()["result"]["mode"] == "insufficient"
    response = client.post(path + "/ask", json={"question": "Who won the 2006 FIFA World Cup?"})
    assert response.json()["result"]["mode"] == "insufficient"


@pytest.mark.parametrize(("answer", "expected"), [
    ("The simulation recorded 1200 completions [1].", "llm"),
    ("The simulation recorded 95 completions [1].", "insufficient"),
])
def test_provider_numbers_must_appear_in_cited_sources(client, monkeypatch, answer, expected):
    path = open_demo(client)
    data = b"The simulation recorded 1,200 completions."
    assert client.post(path + "/documents", files={"files": ("simulation.txt", data, "text/plain")}).status_code == 201
    monkeypatch.setattr(ai, "API_KEY", "mock-numeric-claim-provider")
    monkeypatch.setattr(ai, "chat_json", lambda *args: {"supported": True, "answer": answer, "citations": [1]})
    monkeypatch.setattr(ai, "provider_dense", lambda *args: None)
    result = client.post(path + "/ask", json={"question": "How many completions did the simulation record?"}).json()["result"]
    assert result["mode"] == expected


def test_answer_generation_receives_rewritten_question_and_history(client, monkeypatch):
    path = open_demo(client)
    initial = "How does chunking divide a document?"
    follow_up = "What preserves its context across boundaries?"
    standalone = "How does chunk overlap preserve document context across boundaries?"
    assert client.post(path + "/ask", json={"question": initial}).status_code == 200
    monkeypatch.setattr(ai, "API_KEY", "mock-follow-up-provider")
    monkeypatch.setattr(ai, "provider_dense", lambda *args: None)

    def chat(system, request, *_):
        if system.startswith("Rewrite"):
            assert request["previous_question"] == initial
            return {"query": standalone}
        assert request["question"] == standalone
        assert request["original_follow_up"] == follow_up
        assert request["previous_question"] == initial
        return {"supported": True, "answer": "Overlap preserves context [1].", "citations": [1]}

    monkeypatch.setattr(ai, "chat_json", chat)
    result = client.post(path + "/ask", json={"question": follow_up}).json()["result"]
    assert result["mode"] == "llm"
    assert result["citations"][0]["document"] == "Retrieval & Grounding.txt"


@pytest.mark.parametrize("strategy", ["tfidf", "dense", "hybrid", "hybrid_rerank"])
def test_verbatim_request_has_deterministic_citation_and_refusal(client, strategy):
    path = open_demo(client)
    answer = client.post(path + "/ask", json={
        "question": "Quote the source sentence that explains what hybrid search combines.", "strategy": strategy,
    }).json()["result"]
    assert answer["mode"] == "extractive"
    assert answer["answer"] == "Hybrid search combines keyword matching with vector similarity. [1]"
    assert answer["citations"][0]["document"] == "Retrieval & Grounding.txt"
    answer = client.post(path + "/ask", json={
        "question": "Quote the result that proves hybrid search guarantees perfect recall.", "strategy": strategy,
    }).json()["result"]
    assert answer["mode"] == "insufficient"
