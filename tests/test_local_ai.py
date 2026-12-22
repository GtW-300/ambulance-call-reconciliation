import pytest

from src.core import ollama_runtime as runtime
from src.core.ollama_assistant import get_local_client


@pytest.mark.parametrize("host", [
    "", "https://example.com", "192.0.2.10:11434", "0.0.0.0",
])
def test_client_never_targets_another_computer(monkeypatch, host):
    monkeypatch.setenv("OLLAMA_HOST", host)

    assert get_local_client()._client.base_url.host == "127.0.0.1"


def test_client_uses_the_bundled_local_service(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", runtime.BUNDLED_URL)

    assert get_local_client()._client.base_url.port == 11435


def test_missing_ai_is_described_and_not_raised(monkeypatch):
    def fail():
        raise RuntimeError("No local Ollama service")

    monkeypatch.setattr(runtime, "start_bundled_ollama", fail)
    assert "No local Ollama service" in runtime.find_ai_problem()

    monkeypatch.setattr(runtime, "start_bundled_ollama", lambda: "existing")
    monkeypatch.setattr(runtime, "get_available_models", lambda: ["other"])
    assert "not installed" in runtime.find_ai_problem()

    monkeypatch.setattr(
        runtime, "get_available_models", lambda: ["llama3.2:3b"]
    )
    assert runtime.find_ai_problem() is None
