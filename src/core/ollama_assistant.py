import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import ollama


PROJECT_DIR = Path(__file__).resolve().parents[2]
SETTINGS_FILE = PROJECT_DIR / "config" / "settings.json"


def load_ai_settings():
    with SETTINGS_FILE.open("r", encoding="utf-8-sig") as file:
        settings = json.load(file)

    return settings.get("ai", {})


def get_local_client():
    """
    Return an Ollama client that can only reach this computer.

    OLLAMA_HOST may name a remote server and proxies may be configured, so
    both are overridden: incident data must never leave the machine.
    """
    host = os.environ.get("OLLAMA_HOST", "")

    if "://" not in host:
        host = f"http://{host}"

    if urlsplit(host).hostname not in {"127.0.0.1", "localhost", "::1"}:
        host = "http://127.0.0.1:11434"

    return ollama.Client(host=host, timeout=120, trust_env=False)


def extract_house_number(address):
    """Extract a leading street number when one is present."""
    match = re.match(r"^\s*(\d+[A-Za-z]?)\b", str(address))
    return match.group(1).upper() if match else None


NO_MATCH = "NONE"

ADDRESS_INSTRUCTIONS = (
    "An address was typed with a possible spelling mistake. Choose the one "
    "address in the list that it was meant to be. Allow for misspelled, "
    "missing, or abbreviated words. The city is a postal city and may differ "
    f"from the town in the list. If no street name is close, answer {NO_MATCH}. "
    "Give the reason in one short sentence."
)


def suggest_address_matches(address, candidates, client=None, city=""):
    """
    Return AI suggestions from supplied candidates.

    Different street numbers are rejected before Ollama is called.
    Suggestions are never authoritative verification.
    """

    if not isinstance(address, str) or not address.strip():
        return {"suggestions": [], "status": "INVALID ADDRESS"}

    candidates = [
        candidate.strip()
        for candidate in candidates
        if isinstance(candidate, str) and candidate.strip()
    ]

    if not candidates:
        return {"suggestions": [], "status": "NO CANDIDATES"}

    source_number = extract_house_number(address)

    if source_number:
        candidates = [
            candidate for candidate in candidates
            if extract_house_number(candidate) == source_number
        ]

        if not candidates:
            return {
                "suggestions": [],
                "status": "NO SAFE CANDIDATES - STREET NUMBER MISMATCH"
            }

    ai_settings = load_ai_settings()

    if not ai_settings.get("enabled", False):
        return {"suggestions": [], "status": "AI DISABLED"}

    model = ai_settings.get("model", "llama3.2:3b")

    if client is None:
        client = get_local_client()

    # Limiting the answer to the list stops the model from inventing one.
    schema = {
        "type": "object",
        "properties": {
            "reason": {"type": "string"},
            "best_match": {"type": "string", "enum": [*candidates, NO_MATCH]},
        },
        "required": ["reason", "best_match"],
    }
    listing = "\n".join(f"- {candidate}" for candidate in candidates)

    try:
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": ADDRESS_INSTRUCTIONS},
                {
                    "role": "user",
                    "content": (
                        f"Address: {address}\nCity: {city or 'not given'}\n"
                        f"List:\n{listing}"
                    ),
                },
            ],
            format=schema,
            options={"temperature": 0},
        )
        result = json.loads(response.message.content)
        best = result["best_match"]

        return {
            "suggestions": [best] if best in candidates else [],
            "reason": str(result.get("reason", ""))[:500],
            "status": "AI SUGGESTION - MANUAL REVIEW"
        }

    except Exception:
        return {
            "suggestions": [],
            "status": "AI UNAVAILABLE - MANUAL REVIEW"
        }
