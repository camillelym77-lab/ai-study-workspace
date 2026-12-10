from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver

from . import db


@contextmanager
def open_saver():
    if db.POSTGRES:
        with PostgresSaver.from_conn_string(db.DATABASE_URL) as saver:
            yield saver
    else:
        with SqliteSaver.from_conn_string(str(db.DATA_DIR / "agent-checkpoints.sqlite3")) as saver:
            saver.conn.execute("PRAGMA secure_delete = ON")
            yield saver


def initialize():
    if db.POSTGRES:
        with open_saver() as saver:
            saver.setup()


def remove_threads(thread_ids):
    if thread_ids:
        with open_saver() as saver:
            for thread_id in sorted(thread_ids):
                saver.delete_thread(thread_id)


def approval_graph(saver):
    from typing import TypedDict

    from langgraph.graph import END, START, StateGraph
    from langgraph.types import interrupt

    class ApprovalState(TypedDict, total=False):
        course_id: str
        decision: dict

    def await_approval(state):
        return {"decision": interrupt({"status": "awaiting_approval"})}

    graph = StateGraph(ApprovalState)
    graph.add_node("approval", await_approval)
    graph.add_edge(START, "approval")
    graph.add_edge("approval", END)
    return graph.compile(checkpointer=saver)


def pause(course_id, plan_id):
    with open_saver() as saver:
        approval_graph(saver).invoke({"course_id": course_id}, {"configurable": {"thread_id": plan_id}})


def resume(course_id, plan_id, decision):
    from langgraph.types import Command

    config = {"configurable": {"thread_id": plan_id}}
    with open_saver() as saver:
        graph = approval_graph(saver)
        snapshot = graph.get_state(config)
        if snapshot.values.get("course_id") != course_id:
            raise ValueError("Approval checkpoint is unavailable")
        state = graph.invoke(Command(resume=decision), config) if snapshot.next else snapshot.values
        if state.get("decision") != decision:
            raise ValueError("Approval checkpoint has a different decision")
