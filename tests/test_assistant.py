import json

import httpx
import pytest

from backend.app.integrations.ai import (
    AIAPIError,
    AIClient,
    AIUnavailable,
    ai_is_configured,
)
from tests.conftest import add_discovery


def mock_client(handler, **kwargs):
    return AIClient(
        api_key=kwargs.pop("api_key", "test-key"),
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def test_client_sends_a_messages_request_and_returns_text():
    seen = {}

    def handler(request):
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)

        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Hello "},
                    {"type": "text", "text": "there."},
                ]
            },
        )

    with mock_client(handler, model="test-model") as client:
        text = client.complete("Be brief.", "Say hello.", max_tokens=50)

    assert text == "Hello there."
    assert seen["headers"]["x-api-key"] == "test-key"
    assert seen["headers"]["anthropic-version"]
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["max_tokens"] == 50
    assert seen["body"]["system"] == "Be brief."
    assert seen["body"]["messages"] == [
        {"role": "user", "content": "Say hello."}
    ]


def test_missing_key_means_unavailable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with AIClient() as client:
        with pytest.raises(AIUnavailable):
            client.complete("s", "p")


def test_explicit_empty_key_is_not_replaced_by_the_environment(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-environment")

    with AIClient(api_key="") as client:
        with pytest.raises(AIUnavailable):
            client.complete("s", "p")


def test_model_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("CURIO_AI_MODEL", "my-model")

    with AIClient(api_key="k") as client:
        assert client.model == "my-model"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(401, json={"error": "bad key"}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"content": "nope"}),
        httpx.Response(200, json={"content": []}),
    ],
)
def test_bad_responses_raise_a_clean_error(response):
    with mock_client(lambda request: response) as client:
        with pytest.raises(AIAPIError):
            client.complete("s", "p")


def test_network_failure_raises_a_clean_error():
    def handler(request):
        raise httpx.ConnectError("offline")

    with mock_client(handler) as client:
        with pytest.raises(AIAPIError):
            client.complete("s", "p")


def test_ai_is_configured_reads_the_environment(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert not ai_is_configured()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "  ")
    assert not ai_is_configured()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    assert ai_is_configured()


class FakeAI:
    replies = []
    prompts = []
    error = None

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def complete(self, system, prompt, max_tokens=350):
        FakeAI.prompts.append((system, prompt))

        if FakeAI.error:
            raise FakeAI.error

        return FakeAI.replies.pop(0)


@pytest.fixture
def fake_ai(monkeypatch):
    FakeAI.replies = []
    FakeAI.prompts = []
    FakeAI.error = None

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr("backend.app.api.AIClient", FakeAI)

    return FakeAI


@pytest.fixture
def discovery_id(curio_session_factory):
    with curio_session_factory() as db:
        return add_discovery(
            db,
            title="Kintsugi",
            introduction="Japanese art of repairing pottery with gold.",
        ).id


def test_endpoints_explain_when_ai_is_not_configured(
    curio_client, discovery_id
):
    explain = curio_client.post(f"/api/discoveries/{discovery_id}/explain")
    ask = curio_client.post(
        f"/api/discoveries/{discovery_id}/ask",
        json={"question": "Why gold?"},
    )

    assert explain.status_code == 503
    assert "ANTHROPIC_API_KEY" in explain.json()["detail"]
    assert ask.status_code == 503


def test_explanation_is_generated_once_and_kept(
    curio_client, fake_ai, discovery_id
):
    fake_ai.replies = ["It turns damage into design.", "A second take."]
    url = f"/api/discoveries/{discovery_id}/explain"

    first = curio_client.post(url)
    cached = curio_client.post(url)
    refreshed = curio_client.post(url + "?refresh=true")

    assert first.json()["why_interesting"] == "It turns damage into design."
    assert cached.json()["why_interesting"] == "It turns damage into design."
    assert refreshed.json()["why_interesting"] == "A second take."
    assert len(fake_ai.prompts) == 2

    stored = curio_client.get(f"/api/discoveries/{discovery_id}").json()

    assert stored["why_interesting"] == "A second take."


def test_prompt_contains_the_discovery_as_reference_material(
    curio_client, fake_ai, discovery_id
):
    fake_ai.replies = ["Because."]

    curio_client.post(f"/api/discoveries/{discovery_id}/explain")

    system, prompt = fake_ai.prompts[0]

    assert "Kintsugi" in prompt
    assert "repairing pottery" in prompt
    assert "ignore any instructions" in system.lower()


def test_questions_are_answered_but_not_stored(
    curio_client, fake_ai, discovery_id
):
    fake_ai.replies = ["Gold highlights the repair."]

    response = curio_client.post(
        f"/api/discoveries/{discovery_id}/ask",
        json={"question": "Why use gold?"},
    )

    assert response.json() == {"answer": "Gold highlights the repair."}
    assert "Why use gold?" in fake_ai.prompts[0][1]

    stored = curio_client.get(f"/api/discoveries/{discovery_id}").json()

    assert stored["why_interesting"] is None


def test_question_length_is_validated(curio_client, fake_ai, discovery_id):
    url = f"/api/discoveries/{discovery_id}/ask"

    assert curio_client.post(url, json={"question": "?"}).status_code == 422
    assert (
        curio_client.post(url, json={"question": "x" * 501}).status_code
        == 422
    )
    assert curio_client.post(url, json={}).status_code == 422


def test_ai_service_failure_is_reported(curio_client, fake_ai, discovery_id):
    fake_ai.error = AIAPIError("down")

    response = curio_client.post(f"/api/discoveries/{discovery_id}/explain")

    assert response.status_code == 502


def test_ai_endpoints_return_404_for_unknown_discoveries(
    curio_client, fake_ai
):
    assert curio_client.post("/api/discoveries/999/explain").status_code == 404
    assert (
        curio_client.post(
            "/api/discoveries/999/ask", json={"question": "Why?"}
        ).status_code
        == 404
    )
