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


def suggest_address_matches(address, candidates, client=None):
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

    prompt = {
        "address_to_check": address,
        "allowed_candidates": candidates,
        "instructions": [
            "Compare the address to the supplied candidates.",
            "Only identify plausible matches.",
            "A similar street name does not automatically mean a match.",
            "Do not invent or modify addresses.",
            "Do not infer or assign a municipality.",
            "Return only exact candidate strings from the supplied list.",
            "If none is plausible, return an empty suggestions list."
        ],
        "required_response": {
            "suggestions": ["exact candidate string"],
            "reason": "brief explanation"
        }
    }

    try:
        response = client.chat(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a cautious address comparison assistant. "
                        "Return valid JSON only. If uncertain, return no matches."
                    )
                },
                {
                    "role": "user",
                    "content": json.dumps(prompt)
                }
            ],
            format="json",
            options={"temperature": 0}
        )

        result = json.loads(response.message.content)

        if not isinstance(result, dict):
            raise ValueError("AI response must be a JSON object.")

        proposed = result.get("suggestions", [])

        if not isinstance(proposed, list):
            raise ValueError("AI suggestions must be a list.")

        approved = [
            item for item in proposed
            if isinstance(item, str) and item in candidates
        ]

        return {
            "suggestions": approved,
            "reason": str(result.get("reason", "")),
            "status": "AI SUGGESTION - MANUAL REVIEW"
        }

    except Exception:
        return {
            "suggestions": [],
            "status": "AI UNAVAILABLE - MANUAL REVIEW"
        }
