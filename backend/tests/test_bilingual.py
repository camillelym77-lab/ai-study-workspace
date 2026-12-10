import io
import shutil
import subprocess
from pathlib import Path

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from study import ai, documents


def test_chinese_keywords_rank_a_relevant_passage():
    rows = [{"text": "园区接驳车在西门停靠。"}, {"text": "档案馆通常在周一关闭。"}]
    scores = ai.multilingual_lexical("接驳车在哪个门停靠？", rows)
    assert scores[0] > scores[1]


def test_context_for_comparison_can_use_distinct_documents():
    citations = [{"document_id": key} for key in ("first", "first", "second")]
    assert ai.assemble_context(citations, 2, "Compare the two findings") == [citations[0], citations[2]]


def sample_image(text):
    font_path = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if not font_path.exists() or not shutil.which("tesseract"):
        pytest.skip("Install Tesseract and fonts-noto-cjk to exercise real OCR")
    langs = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=True).stdout
    if "chi_sim" not in langs:
        pytest.skip("Install chi_sim to exercise real OCR")
    image = Image.new("RGB", (1100, 260), "white")
    ImageDraw.Draw(image).text((70, 65), text, font=ImageFont.truetype(str(font_path), 56), fill="black")
    raw = io.BytesIO()
    image.save(raw, format="PNG")
    return raw.getvalue()


def test_chinese_image_and_mixed_scanned_pdf_keep_page_location():
    png = sample_image("中文学习计划 Study Plan")
    _, pages, warnings = documents.extract_detailed("sample.png", png, "chi_sim+eng")
    assert not warnings and "学习计划" in pages[0][1].replace(" ", "")
    assert "Study" in pages[0][1]
    with pymupdf.open() as pdf:
        first = pdf.new_page()
        first.insert_image(pymupdf.Rect(25, 45, 575, 175), stream=png)
        second = pdf.new_page()
        second.insert_text((25, 60), "Page two includes a typed English summary.")
        third = pdf.new_page()
        blank = Image.new("RGB", (400, 120), "white")
        buffer = io.BytesIO()
        blank.save(buffer, format="PNG")
        third.insert_image(pymupdf.Rect(25, 45, 425, 165), stream=buffer.getvalue())
        raw = pdf.tobytes()
    _, passages, warnings = documents.extract_detailed("sample.pdf", raw, "chi_sim+eng")
    assert [location for location, _ in passages] == ["Page 1", "Page 2"]
    assert "学习计划" in passages[0][1].replace(" ", "")
    assert warnings and "Page 3" in warnings[0]
    with pytest.raises(documents.OcrError, match="language pack"):
        documents.extract_detailed("sample.png", png, "zzz")


def test_failed_chinese_ocr_can_retry_the_same_original(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from study import auth, db
    from study.api import app

    png = sample_image("混合检索保留原始资料")
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "POSTGRES", False)
    monkeypatch.setattr(ai, "API_KEY", "")
    monkeypatch.setattr(auth, "SUPABASE_STORAGE", False)
    monkeypatch.setenv("STUDY_ASYNC_INGEST", "0")
    with TestClient(app) as client:
        assert client.post("/api/session/demo").status_code == 201
        course_id = client.get("/api/courses").json()[0]["id"]
        path = f"/api/courses/{course_id}/documents"
        failed = client.post(path, data={"language": "zzz"}, files={"files": ("notes.png", png, "image/png")})
        assert failed.status_code == 201
        fixture = failed.json()["documents"][0]
        assert fixture["status"] == "failed"
        item = path + "/" + fixture["id"]
        assert client.get(item + "/original").content == png
        assert client.post(item + "/retry?language=chi_sim").status_code == 202
        [passage] = client.get(item).json()["passages"]
        assert "混合检索" in passage["text"].replace(" ", "")
        view = client.get(f"/api/courses/{course_id}").json()
        assert any(row["id"] == fixture["id"] and row["status"] == "indexed" for row in view["documents"])
