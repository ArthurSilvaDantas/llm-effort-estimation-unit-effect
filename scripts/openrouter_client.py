import os
import json
import yaml
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
API_KEY  = os.getenv("OPENROUTER_API_KEY")


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "models.yaml"
    with open(config_path) as f:
        return yaml.safe_load(f) or {}


def load_models() -> list[dict]:
    return load_config().get("models") or []


def load_execution_config() -> dict:
    return load_config().get("execution") or {}


class UpstreamError(Exception):
    """
    OpenRouter sometimes answers 200 OK with a body {"error": {"message":...,
    "code": N}} when the upstream provider fails (e.g., temporary overload).
    response.raise_for_status() does not catch this because the HTTP status is 200.
    """

    def __init__(self, message: str, code: int | None):
        super().__init__(message)
        self.code = code


def call_model(model_id: str, provider: str, messages: list[dict]) -> dict:
    """Call a model on OpenRouter and return the full response object."""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    execution_config = load_execution_config()

    payload = {
        "model": model_id,
        "messages": messages,
        "max_tokens": execution_config["max_tokens"],
        "temperature": execution_config["temperature"],
        "provider": {
            "order": [provider],
            "allow_fallbacks": execution_config["fallbacks"],
        },
    }
    if not execution_config["external_tools"]:
        payload["tool_choice"] = "none"

    response = requests.post(
    f"{BASE_URL}/chat/completions",
    headers=headers,
    json=payload,
    timeout=execution_config["request_timeout_seconds"],
)
    response.raise_for_status()
    body = response.json()

    # Upstream error disguised as 200 OK (no "choices", "error" in the body).
    if "choices" not in body and isinstance(body.get("error"), dict):
        err = body["error"]
        raise UpstreamError(err.get("message", "upstream error without message"), err.get("code"))

    return body


def is_retryable_error(error: Exception) -> bool:
    if isinstance(
        error,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    ):
        return True

    if isinstance(error, requests.exceptions.HTTPError):
        response = error.response
        if response is None:
            return False

        status_code = response.status_code
        return status_code == 429 or 500 <= status_code < 600

    if isinstance(error, UpstreamError):
        code = error.code
        return code is not None and (code == 429 or 500 <= code < 600)

    return False


def extract_content(response: dict) -> str:
    """Extract the response text, handling models that return 'thinking' separately."""
    message = response["choices"][0]["message"]
    content = message.get("content")
    if content is not None:
        return content
    # Thinking models may return content=null and put the answer in another field
    for field in ("reasoning_content", "reasoning", "text"):
        alt = message.get(field)
        if alt:
            return alt
    # Nothing extractable: include the full response for diagnosis
    raise ValueError(
        f"Response without extractable content. Available fields: {list(message.keys())}\n"
        f"Full response: {response}"
    )


def parse_json_response(content: str) -> dict:
    """Extract JSON from the response, tolerating markdown code fences."""
    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        content = "\n".join(lines[1:-1])
    return json.loads(content)
