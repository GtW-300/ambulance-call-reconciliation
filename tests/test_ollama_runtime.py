import json
import os

from src.core import ollama_runtime as runtime


def test_existing_ollama_service_is_reused(monkeypatch):
    monkeypatch.setattr(
        runtime, "_healthy",
        lambda url: url == runtime.LOCAL_URL,
    )
    monkeypatch.setattr(
        runtime, "_start_bundled",
        lambda *args: False,
    )

    result = runtime.start_bundled_ollama()

    assert result == "existing"
    assert os.environ["OLLAMA_HOST"] == runtime.LOCAL_URL
    assert os.environ["OLLAMA_NO_CLOUD"] == "1"


def test_bundled_service_is_preferred(monkeypatch):
    monkeypatch.setattr(
        runtime, "_healthy",
        lambda url: url == runtime.BUNDLED_URL,
    )

    result = runtime.start_bundled_ollama()

    assert result == "bundled"
    assert os.environ["OLLAMA_HOST"] == runtime.BUNDLED_URL


def test_missing_services_produce_helpful_error(monkeypatch):
    monkeypatch.setattr(runtime, "_healthy", lambda url: False)
    monkeypatch.setattr(
        runtime, "_start_bundled",
        lambda *args: False,
    )

    import pytest

    with pytest.raises(RuntimeError, match="No local Ollama service"):
        runtime.start_bundled_ollama()


def test_available_models_reads_local_api(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({
                "models": [
                    {"name": "llama3.2:3b"},
                    {"name": "qwen2.5:3b"},
                ]
            }).encode("utf-8")

    monkeypatch.setenv("OLLAMA_HOST", runtime.LOCAL_URL)
    monkeypatch.setattr(
        runtime.urllib.request,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(),
    )

    assert runtime.get_available_models() == [
        "llama3.2:3b",
        "qwen2.5:3b",
    ]
