import atexit
import os
import subprocess
import time
import urllib.request
import json
from pathlib import Path

from src.core.ollama_assistant import load_ai_settings
from src.core.resource_paths import resource_path


BUNDLED_HOST = "127.0.0.1:11435"
LOCAL_HOST = "127.0.0.1:11434"
BUNDLED_URL = f"http://{BUNDLED_HOST}"
LOCAL_URL = f"http://{LOCAL_HOST}"

_process = None
_using_bundled = False


def _healthy(url):
    try:
        with urllib.request.urlopen(
            f"{url}/api/tags", timeout=2
        ) as response:
            return response.status == 200
    except Exception:
        return False


def get_available_models():
    """Return model names installed on the active local Ollama service."""
    host = os.environ.get("OLLAMA_HOST", LOCAL_URL)

    if not host.startswith("http"):
        host = f"http://{host}"

    try:
        with urllib.request.urlopen(
            f"{host}/api/tags", timeout=5
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))

        return [
            item.get("name")
            for item in payload.get("models", [])
            if isinstance(item, dict) and item.get("name")
        ]
    except Exception:
        return []


def _start_bundled(runtime_dir, model_dir, timeout):
    global _process, _using_bundled

    executable = runtime_dir / "ollama.exe"

    if not executable.exists() or not (model_dir / "manifests").exists():
        return False

    env = os.environ.copy()
    env["OLLAMA_MODELS"] = str(model_dir)
    env["OLLAMA_HOST"] = BUNDLED_URL
    env["OLLAMA_NO_CLOUD"] = "1"

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        _process = subprocess.Popen(
            [str(executable), "serve"],
            cwd=str(runtime_dir),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )

        deadline = time.time() + timeout

        while time.time() < deadline:
            if _process.poll() is not None:
                stop_bundled_ollama()
                return False

            if _healthy(BUNDLED_URL):
                os.environ["OLLAMA_HOST"] = BUNDLED_URL
                os.environ["OLLAMA_NO_CLOUD"] = "1"
                _using_bundled = True
                atexit.register(stop_bundled_ollama)
                return True

            time.sleep(1)

    except Exception:
        pass

    stop_bundled_ollama()
    return False


def start_bundled_ollama(timeout=90):
    """
    Prefer the bundled offline runtime.

    If it is unavailable, use an already-running local Ollama service.
    Never download a runtime or model automatically.
    """
    global _using_bundled

    # Reuse an already-running bundled service.
    if _healthy(BUNDLED_URL):
        os.environ["OLLAMA_HOST"] = BUNDLED_URL
        os.environ["OLLAMA_NO_CLOUD"] = "1"
        _using_bundled = True
        return "bundled"

    runtime_dir = resource_path("ollama", "runtime")
    model_dir = resource_path("ollama", "models")

    if _start_bundled(runtime_dir, model_dir, timeout):
        return "bundled"

    # Fall back to the user's existing local Ollama installation.
    if _healthy(LOCAL_URL):
        os.environ["OLLAMA_HOST"] = LOCAL_URL
        os.environ["OLLAMA_NO_CLOUD"] = "1"
        _using_bundled = False
        return "existing"

    raise RuntimeError(
        "No local Ollama service is available.\n\n"
        "Install Ollama and start its local service, or use an installer "
        "that includes the bundled offline runtime and model.\n\n"
        "GFAC does not download models automatically."
    )


def find_ai_problem():
    """Start local AI and describe what is wrong, or return None."""
    settings = load_ai_settings()

    if not settings.get("enabled", False):
        return None

    try:
        start_bundled_ollama()
    except Exception as error:
        return str(error)

    model = settings.get("model", "llama3.2:3b")

    if model not in get_available_models():
        return (
            f"The local AI model '{model}' is not installed. "
            "GFAC does not download models automatically."
        )

    return None


def stop_bundled_ollama():
    global _process, _using_bundled

    # Never stop the user's separately installed Ollama service.
    if _process is not None and _process.poll() is None:
        _process.terminate()

        try:
            _process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            _process.kill()

    _process = None
    _using_bundled = False
