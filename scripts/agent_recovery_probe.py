"""Run an isolated two-crash acceptance probe against local Qwen/Nomic and SQLite."""
import argparse
import json
import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx

ROOT = Path(__file__).resolve().parents[1]


def child(port, gate, marker):
    import uvicorn
    from study import ai, learning

    def wait_for_termination():
        marker.touch()
        while True:
            sleep(1)

    if gate == "before-plan":
        original = ai.chat_json

        def pause_generation(system, *args, **kwargs):
            if system.startswith("Design a study plan"):
                wait_for_termination()
            return original(system, *args, **kwargs)

        ai.chat_json = pause_generation
    elif gate == "after-decision":
        original = learning.resume_planning

        def pause_approval(*args, **kwargs):
            original(*args, **kwargs)
            wait_for_termination()

        learning.resume_planning = pause_approval
    uvicorn.run("study.api:app", host="127.0.0.1", port=port, log_level="warning")


def wait_for(check, seconds=35):
    limit = monotonic() + seconds
    while monotonic() < limit:
        if check():
            return
        sleep(.15)
    raise RuntimeError("Timed out waiting for the recovery probe")


def expect_response(response, code):
    if response.status_code != code:
        raise RuntimeError(f"Expected HTTP {code}, got {response.status_code}: {response.text[:300]}")
    return response.json() if response.content else None


def probe(automatic=False):
    with TemporaryDirectory(prefix="studypilot-agent-") as directory:
        data = Path(directory)
        marker = data / "gate"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "PYTHONPATH": str(ROOT / "backend"), "STUDY_DATA_DIR": directory,
               "DATABASE_URL": "", "SUPABASE_URL": "", "STUDY_REQUIRE_DEPLOYMENT_CONFIG": "0",
               "STUDY_DEMO_ENABLED": "1", "STUDY_LOCAL_ACCOUNTS": "1", "STUDY_ASYNC_INGEST": "0",
               "STUDY_PREVIEW_PROXY_KEY": "", "STUDY_SECURE_COOKIES": "0", "STUDY_READINESS_WORKER": "0",
               "OPENAI_API_KEY": "local-probe", "STUDY_EMBEDDING_API_KEY": "local-probe",
               "STUDY_MODEL_BASE_URL": "http://127.0.0.1:7866/v1",
               "STUDY_EMBEDDING_BASE_URL": "http://127.0.0.1:7865/v1",
               "STUDY_CHAT_MODEL": "qwen3-0.6b-q4", "STUDY_EMBEDDING_MODEL": "nomic-embed-text-v1.5",
               "STUDY_MODEL_JSON_SCHEMA": "1", "STUDY_EMBEDDING_DIMENSIONS": "768",
               "STUDY_MODEL_DISABLE_THINKING": "1", "STUDY_MODEL_TEMPERATURE": "0",
               "STUDY_AUTO_RESUME": "1" if automatic else "0"}

        def ready():
            try:
                return httpx.get(base + "/api/ready", timeout=.4).is_success
            except httpx.HTTPError:
                return False

        with (data / "server.log").open("w") as log, httpx.Client(base_url=base, timeout=55) as client:
            def start(gate="none"):
                marker.unlink(missing_ok=True)
                process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--child",
                                           str(port), gate, str(marker)], env=env, cwd=ROOT, stdout=log, stderr=log)
                try:
                    wait_for(ready)
                except Exception:
                    process.terminate()
                    process.wait(timeout=10)
                    raise
                return process

            def crash(process, path, payload, key):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    posted = executor.submit(client.post, path, json=payload, headers={"Idempotency-Key": key})
                    wait_for(lambda: marker.exists() or posted.done())
                    if not marker.exists():
                        response = posted.result()
                        raise RuntimeError(f"Request completed before the interruption gate: {response.status_code}")
                    process.kill()
                    process.wait(timeout=8)
                    try:
                        posted.result()
                    except httpx.TransportError:
                        return process.returncode
                    raise RuntimeError("The interrupted request unexpectedly returned a response")

            process = start("before-plan")
            try:
                expect_response(client.post("/api/session/demo"), 201)
                course = expect_response(client.get("/api/courses"), 200)[0]["id"]
                endpoint = f"/api/courses/{course}"
                date_cases = [
                    ("Review retrieval for the exam on 2026-12-17. I can study 30 minutes per day.",
                     "2026-12-17", 30, "UTC"),
                    ("从2026年12月10日开始，12月18日考试，每天一个半小时，北京时间",
                     "2026-12-18", 90, "Asia/Shanghai"),
                    ("Task due December 17; exam December 18; 1 hour 15 minutes each day; UTC+08:00",
                     "2026-12-17", 75, "UTC+08:00"),
                    ("12月18日前完成，明天开始，每天30分钟", "2026-12-18", 30, "UTC"),
                ]
                parsed = []
                for goal, deadline, minutes, zone in date_cases:
                    result = expect_response(client.post(endpoint + "/planning-intent", json={
                        "goal": goal, "start": "2026-12-10", "timezone": "UTC",
                    }), 200)
                    assert (result["deadline"], result["minutes_per_day"], result["timezone"]) == (deadline, minutes, zone)
                    assert not result["conflicts"]
                    parsed.append({key: result[key] for key in (
                        "goal", "start", "deadline", "exam_date", "minutes_per_day", "timezone", "priorities")})
                assert any(case["priorities"] for case in parsed), "Qwen returned no priority suggestions"
                no_date = expect_response(client.post(endpoint + "/planning-intent", json={
                    "goal": "I want to review vector retrieval for 20 minutes daily.", "start": "2026-12-10",
                }), 200)
                assert no_date["deadline"] is None and "deadline" in no_date["missing"]

                today = date.today()
                payload = {"goal": "Prepare for the exam: review hybrid search and source citations",
                           "start": today.isoformat(), "deadline": (today + timedelta(days=7)).isoformat(),
                           "minutes_per_day": 30}
                killed_draft = crash(process, endpoint + "/plans", payload, "local-probe-draft-001")
                process = start("after-decision")
                state = expect_response(client.get(endpoint), 200)
                assert not state["tasks"] and not state["plans"]
                run = state["agent_runs"][0]
                assert run["status"] == "running" and run["attempts"] == 1
                resume = f"{endpoint}/plan-runs/{run['id']}/resume"
                if automatic:
                    wait_for(lambda: expect_response(client.get(endpoint), 200)["plans"])
                    plan = expect_response(client.get(endpoint), 200)["plans"][0]
                else:
                    plan = expect_response(client.post(resume), 200)
                assert plan["id"] == run["id"] and plan["status"] == "pending"
                assert plan["payload"]["validation"]["valid"]
                trace_id = plan["payload"]["trace_id"]
                traces = expect_response(client.get(endpoint + "/traces"), 200)
                trace = next(row["payload"] for row in traces if row["id"] == trace_id)
                steps = [step["name"] for step in trace["steps"]]
                assert steps.count("Model tool request") == steps.count("retrieve_documents") == 1
                assert trace["tokens"]["embedding"] > 0
                replay = expect_response(client.post(endpoint + "/plans", json=payload,
                    headers={"Idempotency-Key": "local-probe-draft-001"}), 201)
                assert replay["id"] == run["id"]

                tasks = plan["payload"]["tasks"]
                tasks[0]["title"] = "Confirm the edited study task"
                decision = {"action": "approve", "tasks": tasks}
                decision_url = f"{endpoint}/plans/{run['id']}/decision"
                killed_decision = crash(process, decision_url, decision, "local-probe-decision-001")
                process = start()
                state = expect_response(client.get(endpoint), 200)
                assert not state["tasks"] and state["agent_runs"][0]["status"] == "deciding"
                if automatic:
                    wait_for(lambda: expect_response(client.get(endpoint), 200)["tasks"])
                else:
                    assert expect_response(client.post(resume), 200)["status"] == "approved"
                assert expect_response(client.post(decision_url, json=decision,
                    headers={"Idempotency-Key": "local-probe-decision-001"}), 200)["status"] == "approved"
                final = expect_response(client.get(endpoint), 200)
                assert len(final["tasks"]) == len(tasks)
                assert sum(task["title"] == tasks[0]["title"] for task in final["tasks"]) == 1
                events = final["agent_runs"][0]["events"]
                assert [row["status"] for row in events] == [
                    "queued", "running", "resuming", "awaiting_approval", "deciding", "resuming_decision", "approved",
                ]
                expect_response(client.delete(endpoint + "/memory?scope=planning"), 204)
                expect_response(client.post(resume), 404)
                assert not expect_response(client.get(endpoint), 200)["tasks"]
                return {"models": [env["STUDY_CHAT_MODEL"], env["STUDY_EMBEDDING_MODEL"]],
                        "date_cases": parsed, "missing_deadline_retained": True, "run_id": run["id"],
                        "draft_process_exit": killed_draft, "approval_process_exit": killed_decision,
                        "provider_retrieval_steps": steps.count("retrieve_documents"),
                        "model_tool_requests": steps.count("Model tool request"),
                        "trace_tokens": trace["tokens"], "saved_tasks": len(tasks), "draft_mode": plan["payload"]["mode"],
                        "events": events, "automatic_resume": automatic,
                        "idempotent_replays": ["draft", "approval"], "erased_run_returns_404": True}
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", nargs=3, metavar=("PORT", "GATE", "MARKER"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--automatic", action="store_true")
    args = parser.parse_args()
    if args.child:
        child(int(args.child[0]), args.child[1], Path(args.child[2]))
    else:
        report = json.dumps(probe(args.automatic), ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(report)
        print(report)
