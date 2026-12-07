"""The analyst end to end, with a fake Claude: no network, no API key, nothing billed."""

import json

import anthropic
import httpx
import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
from fastapi.testclient import TestClient

from app.api.routes.analyst import get_client
from app.config import get_settings
from app.db import session_scope
from app.main import app
from app.models import Conversation, ConversationMessage
from tests.helpers import ACCOUNT, capitec_csv

pytestmark = pytest.mark.usefixtures("db")
PERSON = "Zandi Mokoena"


def statement() -> bytes:
    rows, bal, n = [], 0.0, 0

    def add(day, desc, parent, cat, amount):
        nonlocal bal, n
        n += 1
        bal += amount
        money_in = f"{amount:.2f}" if amount > 0 else ""
        money_out = f"{amount:.2f}" if amount < 0 else ""
        rows.append(f"{n},{ACCOUNT},{day},{day} 10:00,{desc},X,{parent},{cat},{money_in},{money_out},,{bal:.2f}")

    for m in range(1, 8):
        mm = f"2026-{m:02d}"
        add(f"{mm}-02", "Pick n Pay Pretoria (Card 1234)", "Food", "Groceries", -800.00)
        add(f"{mm}-10", f"Banking App Immediate Payment: {PERSON}", "Other", "Other", -500.00)
        add(f"{mm}-25", "Payment Received: Acme Payroll Transfer", "Other Income", "Wage", 9000.00)
    return capitec_csv(rows)


def reply(content, stop="end_turn", tokens=(100, 50)):
    return Message(
        id="msg",
        type="message",
        role="assistant",
        model="claude-test",
        content=content,
        stop_reason=stop,
        usage=Usage(input_tokens=tokens[0], output_tokens=tokens[1]),
    )


class FakeClaude:
    """Asks for one tool, then answers quoting the first figure the tool returned."""

    def __init__(self, extra_text=""):
        self.calls: list[dict] = []
        self.extra_text = extra_text
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs, default=str)))
        last = kwargs["messages"][-1]
        if isinstance(last["content"], str):
            return reply([ToolUseBlock(id="t1", type="tool_use", name="spending_breakdown", input={})], "tool_use")
        result = json.loads(last["content"][0]["content"])
        figure = result["total_spent"]
        return reply([TextBlock(type="text", text=f"You spent {figure}. Person 1 got money too.{self.extra_text}")])


@pytest.fixture
def fake():
    return FakeClaude()


@pytest.fixture
def client(fake, monkeypatch):
    monkeypatch.setenv("MMO_ANTHROPIC_API_KEY", "test-key-not-real")
    get_settings.cache_clear()
    app.dependency_overrides[get_client] = lambda: fake
    with TestClient(app) as c:
        assert c.post("/api/v1/imports", files={"file": ("s.csv", statement(), "text/csv")}).status_code == 201
        yield c
    app.dependency_overrides.clear()


def test_ask_runs_tools_restores_names_and_checks_figures(client, fake):
    r = client.post("/api/v1/analyst/ask", json={"question": f"How much did I send {PERSON}?"})
    assert r.status_code == 200, r.text
    body = r.json()
    msg = body["message"]
    assert msg["text"].startswith("You spent R")
    assert PERSON in msg["text"]  # "Person 1" turned back into the name
    assert msg["unchecked"] == []
    assert msg["tools_used"] == ["spending_breakdown"]
    assert body["title"].startswith("How much did I send")
    # Claude never saw the name: not in the question, not in any tool result.
    sent = json.dumps(fake.calls)
    assert PERSON.lower() not in sent.lower() and "Person 1" in sent
    # The documented loop: assistant content returned unchanged, then the matching tool_result.
    second = fake.calls[1]["messages"]
    assert second[-2]["content"][0]["type"] == "tool_use"
    assert second[-1]["content"][0]["tool_use_id"] == "t1"


def test_made_up_amounts_are_flagged(client, monkeypatch):
    app.dependency_overrides[get_client] = lambda: FakeClaude(extra_text=" You could save R4 321.00.")
    msg = client.post("/api/v1/analyst/ask", json={"question": "Where does my money go?"}).json()["message"]
    assert msg["unchecked"] == ["R4 321.00"]


def test_follow_up_keeps_history_with_aliases(client, fake):
    first = client.post("/api/v1/analyst/ask", json={"question": "Spending?"}).json()
    cid = first["conversation_id"]
    second = client.post("/api/v1/analyst/ask", json={"question": "And then?", "conversation_id": cid})
    assert second.status_code == 200
    history = fake.calls[-2]["messages"]  # first request of the second turn
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert "Person 1" in history[1]["content"] and PERSON not in history[1]["content"]
    conv = client.get(f"/api/v1/analyst/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]
    listed = client.get("/api/v1/analyst/conversations").json()["conversations"]
    assert [c["id"] for c in listed] == [cid]


def test_delete_conversation(client):
    cid = client.post("/api/v1/analyst/ask", json={"question": "Spending?"}).json()["conversation_id"]
    assert client.delete(f"/api/v1/analyst/conversations/{cid}").status_code == 200
    assert client.get(f"/api/v1/analyst/conversations/{cid}").status_code == 404
    with session_scope() as s:
        assert s.query(ConversationMessage).count() == 0


def test_other_peoples_conversations_are_invisible(client):
    with session_scope() as s:
        s.add(Conversation(id="someone-elses", user_id="another-user", title="Private"))
    assert client.get("/api/v1/analyst/conversations/someone-elses").status_code == 404
    r = client.post("/api/v1/analyst/ask", json={"question": "Hi", "conversation_id": "someone-elses"})
    assert r.status_code == 404


def test_daily_allowance(client, monkeypatch):
    monkeypatch.setenv("MMO_AI_DAILY_TOKEN_BUDGET", "200")
    get_settings.cache_clear()
    assert client.post("/api/v1/analyst/ask", json={"question": "One"}).status_code == 200  # uses 300 tokens
    r = client.post("/api/v1/analyst/ask", json={"question": "Two"})
    assert r.status_code == 429 and "allowance" in r.json()["detail"]
    assert client.get("/api/v1/analyst/status").json()["daily_allowance_used_pct"] == 100


def test_claude_unreachable_saves_nothing(client):
    class Down:
        messages = None

        def __init__(self):
            self.messages = self

        def create(self, **_):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    app.dependency_overrides[get_client] = Down
    r = client.post("/api/v1/analyst/ask", json={"question": "Spending?"})
    assert r.status_code == 502 and "try again" in r.json()["detail"].lower()
    with session_scope() as s:
        assert s.query(Conversation).count() == 0


def test_status_and_validation(client):
    s = client.get("/api/v1/analyst/status").json()
    assert s["configured"] is True and s["daily_allowance_used_pct"] == 0
    assert client.post("/api/v1/analyst/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/v1/analyst/ask", json={"question": "x" * 1001}).status_code == 422


def test_conversations_are_exported_and_deleted_with_your_data(client):
    client.post("/api/v1/analyst/ask", json={"question": "Spending?"})
    tables = client.get("/api/v1/account/export").json()["tables"]
    assert len(tables["conversations"]) == 1 and len(tables["conversation_messages"]) == 2


def test_switched_off_without_a_key():
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        assert c.get("/api/v1/analyst/status").json()["configured"] is False
        r = c.post("/api/v1/analyst/ask", json={"question": "Spending?"})
        assert r.status_code == 503 and "MMO_ANTHROPIC_API_KEY" in r.json()["detail"]


def test_no_data_yet(monkeypatch, fake):
    monkeypatch.setenv("MMO_ANTHROPIC_API_KEY", "test-key-not-real")
    get_settings.cache_clear()
    app.dependency_overrides[get_client] = lambda: fake
    with TestClient(app) as c:
        r = c.post("/api/v1/analyst/ask", json={"question": "Spending?"})
    app.dependency_overrides.clear()
    assert r.status_code == 400 and "Upload a statement" in r.json()["detail"]


def test_an_empty_key_means_switched_off(monkeypatch):
    monkeypatch.setenv("MMO_ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        assert c.get("/api/v1/analyst/status").json()["configured"] is False
        assert c.post("/api/v1/analyst/ask", json={"question": "Spending?"}).status_code == 503
