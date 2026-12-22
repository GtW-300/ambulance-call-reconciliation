import json

from src.core.ollama_assistant import get_local_client, load_ai_settings


PROTECTED_FIELDS = {
    "ops_report": {
        "EMS Response Number - eResponse.04",
    }
}


def suggest_header_mapping(headers, canonical_fields, source, client=None):
    """Suggest unfamiliar header mappings using local Ollama."""

    if source not in {"call_log", "active_alert", "ops_report"}:
        raise ValueError(f"Unknown source type: {source}")

    if not headers or not canonical_fields:
        return {"suggestions": [], "status": "NO HEADERS OR FIELDS"}

    protected = PROTECTED_FIELDS.get(source, set())
    available_fields = [
        field for field in canonical_fields
        if field not in protected
    ]

    if not available_fields:
        return {"suggestions": [], "status": "NO AI-ELIGIBLE FIELDS"}

    ai_settings = load_ai_settings()

    if not ai_settings.get("enabled", False):
        return {"suggestions": [], "status": "AI DISABLED"}

    if client is None:
        client = get_local_client()

    model = ai_settings.get("model", "llama3.2:3b")

    prompt = {
        "source": source,
        "unrecognized_headers": headers,
        "available_canonical_fields": available_fields,
        "instructions": [
            "Suggest a mapping only when the meaning is clear.",
            "Do not invent canonical fields.",
            "Do not map one source header to multiple fields.",
            "Do not guess when a header is ambiguous.",
            "Never map protected fields.",
            "Return exact original header and canonical field strings.",
            "If uncertain, return an empty suggestions list."
        ],
        "required_response": {
            "suggestions": [
                {
                    "original_header": "exact source header",
                    "canonical_field": "exact canonical field",
                    "reason": "brief explanation"
                }
            ]
        }
    }

    try:
        response = client.chat(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a cautious spreadsheet header "
                        "classification assistant. Return valid JSON only. "
                        "Never guess. Uncertain mappings must be omitted."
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
            raise ValueError("Suggestions must be a list.")

        valid_suggestions = []
        used_headers = set()
        used_fields = set()

        for item in proposed:
            if not isinstance(item, dict):
                continue

            original = item.get("original_header")
            canonical = item.get("canonical_field")

            if original not in headers or canonical not in available_fields:
                continue

            if original in used_headers or canonical in used_fields:
                continue

            valid_suggestions.append({
                "original_header": original,
                "canonical_field": canonical,
                "reason": str(item.get("reason", "")),
                "status": "AI SUGGESTION - MANUAL REVIEW"
            })

            used_headers.add(original)
            used_fields.add(canonical)

        return {
            "suggestions": valid_suggestions,
            "status": "AI SUGGESTION - MANUAL REVIEW"
        }

    except Exception:
        return {
            "suggestions": [],
            "status": "AI UNAVAILABLE - MANUAL REVIEW"
        }
