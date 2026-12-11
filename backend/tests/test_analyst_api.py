"""The analyst end to end, with a fake Claude: no network, no API key, nothing billed."""

import json

import anthropic
import httpx
import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
from fastapi.testclient import TestClient

from app.ai import agent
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


class FakeStream:
    """Stands in for the SDK's streaming helper: text arrives in small pieces."""

    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    @property
    def text_stream(self):
        for block in self.message.content:
            if block.type == "text":
                for i in range(0, len(block.text), 3):  # 3 characters at a time, so "Person 1" gets split
                    yield block.text[i : i + 3]

    def get_final_message(self):
        return self.message


class FakeClaude:
    """Asks for its tools, then answers quoting the first figure the spending tool returned."""

    def __init__(self, extra_text="", tools=(("spending_breakdown", {}),)):
        self.calls: list[dict] = []
        self.extra_text = extra_text
        self.tools = tools
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs, default=str)))
        last = kwargs["messages"][-1]
        if isinstance(last["content"], str):
            uses = [
                ToolUseBlock(id=f"t{i + 1}", type="tool_use", name=n, input=a) for i, (n, a) in enumerate(self.tools)
            ]
            return reply([TextBlock(type="text", text="Let me look."), *uses], "tool_use")
        result = json.loads(last["content"][0]["content"])
        figure = result["total_spent"]
        return reply([TextBlock(type="text", text=f"You spent {figure}. Person 1 got money too.{self.extra_text}")])

    def stream(self, **kwargs):
        return FakeStream(self.create(**kwargs))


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
    assert second[-2]["content"][1]["type"] == "tool_use"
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


def events(response) -> list[tuple[str, dict]]:
    out = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_sends_status_then_words_then_the_checked_answer(client, fake):
    r = client.post("/api/v1/analyst/ask/stream", json={"question": f"What did {PERSON} get?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    evs = events(r)
    kinds = [k for k, _ in evs]
    assert kinds[0] == "text" and "status" in kinds and kinds[-1] == "done"
    assert evs[kinds.index("status")][1]["text"] == "Breaking down your spending"
    after_status = kinds.index("status") + 1
    streamed = "".join(d["text"] for k, d in evs[after_status:] if k == "text")
    done = evs[-1][1]
    assert streamed == done["message"]["text"]  # names restored even though "Person 1" arrived in pieces
    assert PERSON in streamed and "Person 1" not in streamed
    assert done["message"]["unchecked"] == [] and done["conversation_id"]
    assert PERSON.lower() not in json.dumps(fake.calls).lower()
    listed = client.get("/api/v1/analyst/conversations").json()["conversations"]
    assert [c["id"] for c in listed] == [done["conversation_id"]]


def test_stream_failure_is_reported_and_nothing_is_saved(client):
    class Down(FakeClaude):
        def stream(self, **_):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    app.dependency_overrides[get_client] = Down
    evs = events(client.post("/api/v1/analyst/ask/stream", json={"question": "Spending?"}))
    assert evs == [("error", {"detail": "Claude could not be reached just now. Try again in a minute."})]
    with session_scope() as s:
        assert s.query(Conversation).count() == 0


def test_stream_checks_come_first(client, monkeypatch):
    monkeypatch.setenv("MMO_AI_DAILY_TOKEN_BUDGET", "0")
    get_settings.cache_clear()
    assert client.post("/api/v1/analyst/ask/stream", json={"question": "Hi"}).status_code == 429
    assert (
        client.post("/api/v1/analyst/ask/stream", json={"question": "Hi", "conversation_id": "nope"}).status_code == 404
    )


def test_goals_and_charts_are_saved_with_the_answer(client):
    app.dependency_overrides[get_client] = lambda: FakeClaude(
        tools=(
            ("spending_breakdown", {}),
            ("remember_goal", {"goal": "Keep sending Person 1 R500 a month"}),
            ("add_chart", {"source": "income_vs_spending", "months": 6}),
        )
    )
    msg = client.post("/api/v1/analyst/ask", json={"question": "Remember my goal"}).json()["message"]
    assert msg["goals_saved"] == [f"Keep sending {PERSON} R500 a month"]
    assert msg["charts"][0]["title"] == "Income and spending by month" and msg["charts"][0]["kind"] == "bar"
    goals = client.get("/api/v1/analyst/goals").json()["goals"]
    assert [g["text"] for g in goals] == [f"Keep sending {PERSON} R500 a month"]
    # Audit F18: a suggested goal waits for you, and is not given to the analyst until confirmed.
    assert goals[0]["confirmed"] is False
    with session_scope() as s:
        assert agent._context(s, "00000000-0000-0000-0000-000000000001").goals == []
    assert client.post(f"/api/v1/analyst/goals/{goals[0]['id']}/confirm").status_code == 200
    assert client.get("/api/v1/analyst/goals").json()["goals"][0]["confirmed"] is True
    with session_scope() as s:
        assert agent._context(s, "00000000-0000-0000-0000-000000000001").goals == [goals[0]["text"]]
    tables = client.get("/api/v1/account/export").json()["tables"]
    assert len(tables["goals"]) == 1
    assert client.delete(f"/api/v1/analyst/goals/{goals[0]['id']}").status_code == 200
    assert client.get("/api/v1/analyst/goals").json()["goals"] == []
    assert client.delete(f"/api/v1/analyst/goals/{goals[0]['id']}").status_code == 404


def test_tokens_count_even_when_an_answer_breaks_off(client):
    """Audit F6: leaving mid-answer, or an error after Claude replied, must still use up allowance."""
    from app.models import AiUsage

    class BreaksMidStream(FakeClaude):
        def stream(self, **kwargs):
            message = self.create(**kwargs)

            class Cut(FakeStream):
                current_message_snapshot = message

                @property
                def text_stream(self):
                    yield "You spent"
                    raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

            return Cut(message)

    app.dependency_overrides[get_client] = BreaksMidStream
    evs = events(client.post("/api/v1/analyst/ask/stream", json={"question": "Spending?"}))
    assert evs[-1][0] == "error"
    with session_scope() as s:
        assert s.query(Conversation).count() == 0  # no answer saved...
        assert sum(u.tokens for u in s.query(AiUsage).all()) == 150  # ...but the tokens were counted
        assert agent.tokens_used_today(s, "00000000-0000-0000-0000-000000000001") == 150


def test_no_database_connection_is_held_while_claude_answers(client):
    """Audit F7: a slow answer used to keep a pool connection busy; about 15 at once stalled every screen."""
    from app.db import get_engine

    seen: list[int] = []

    class Watching(FakeClaude):
        def create(self, **kwargs):
            seen.append(get_engine().pool.checkedout())
            return super().create(**kwargs)

    app.dependency_overrides[get_client] = Watching
    assert client.post("/api/v1/analyst/ask", json={"question": "Spending?"}).status_code == 200
    events(client.post("/api/v1/analyst/ask/stream", json={"question": "Spending?"}))
    assert seen and all(n == 0 for n in seen), seen
