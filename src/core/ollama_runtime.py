import atexit
import os
import subprocess
import time
import urllib.request
import json
from pathlib import Path

from src.core.resource_paths import resource_path

OLLAMA_HOST = "127.0.0.1:11435"
OLLAMA_URL = f"http://{OLLAMA_HOST}"
_process = None

def _healthy():
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=2) as response:
            return response.status == 200
    except Exception:
        return False

def start_bundled_ollama(timeout=90):
    global _process

    if _healthy():
        os.environ["OLLAMA_HOST"] = OLLAMA_URL
        return

    runtime_dir = resource_path("ollama", "runtime")
    model_dir = resource_path("ollama", "models")
    executable = runtime_dir / "ollama.exe"

    if not executable.exists() or not (model_dir / "manifests").exists():
        raise FileNotFoundError("The bundled local AI runtime or model is missing.")

    env = os.environ.copy()
    env["OLLAMA_MODELS"] = str(model_dir)
    env["OLLAMA_HOST"] = OLLAMA_URL
    env["OLLAMA_NO_CLOUD"] = "1"

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    _process = subprocess.Popen(
        [str(executable), "serve"],
        cwd=str(runtime_dir),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )

    os.environ["OLLAMA_HOST"] = OLLAMA_URL
    os.environ["OLLAMA_NO_CLOUD"] = "1"

    deadline = time.time() + timeout
    while time.time() < deadline:
        if _process.poll() is not None:
            raise RuntimeError("The bundled Ollama service stopped during startup.")
        if _healthy():
            atexit.register(stop_bundled_ollama)
            return
        time.sleep(1)

    stop_bundled_ollama()
    raise TimeoutError("The bundled local AI service did not become ready.")

def stop_bundled_ollama():
    global _process
    if _process is not None and _process.poll() is None:
        _process.terminate()
        try:
            _process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            _process.kill()
    _process = None
