"""LLM client (Anthropic Claude) used by the track-record parsers in
speedhive.utils.llm_track_records.

Config is env-var based -- ANTHROPIC_API_KEY / ANTHROPIC_MODEL, or their
per-org variants ANTHROPIC_API_KEY_<org_id> / ANTHROPIC_MODEL_<org_id> when an
org_id is given, falling back to the bare name as a shared default. Resolution
goes through speedhive.settings, which any process (a CLI invocation or a host
application) resolves the same way. The model defaults to DEFAULT_MODEL when
nothing is configured.
"""
import copy
import functools
import json
import os
from typing import TYPE_CHECKING, Any, List, Optional

from speedhive.settings import get_org_env_var

if TYPE_CHECKING:  # pragma: no cover
    import anthropic


def _anthropic():
    """The SDK is an optional extra: `pip install "speedhive-tools[llm]"`."""
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError(
            'Claude parsing needs the anthropic package: pip install "speedhive-tools[llm]"'
        ) from exc
    return anthropic

DEFAULT_MODEL = "claude-haiku-5-5"

# Extraction is a classification-shaped task; low effort keeps adaptive
# thinking short and the per-scan cost down.
DEFAULT_EFFORT = "low"


def get_anthropic_api_key(org_id: Optional[int] = None) -> Optional[str]:
    if org_id is not None:
        return get_org_env_var("ANTHROPIC_API_KEY", org_id)
    return os.environ.get("ANTHROPIC_API_KEY")


def get_anthropic_model(org_id: Optional[int] = None) -> str:
    if org_id is not None:
        configured = get_org_env_var("ANTHROPIC_MODEL", org_id)
    else:
        configured = os.environ.get("ANTHROPIC_MODEL")
    return configured or DEFAULT_MODEL


@functools.lru_cache(maxsize=8)
def _client(api_key: str, timeout_s: Optional[float]) -> "anthropic.Anthropic":
    """One SDK client per (key, timeout): it owns a connection pool, so making
    a new one per call (and never closing it) leaks sockets in a long scan."""
    kwargs: dict = {"api_key": api_key}
    if timeout_s:
        kwargs["timeout"] = timeout_s
    return _anthropic().Anthropic(**kwargs)


def _strict_schema(schema: dict) -> dict:
    """Claude structured outputs require `additionalProperties: false` on every
    object. The shared schemas in llm_track_records stay provider-neutral, so
    the adaptation happens here on a copy."""
    schema = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                node.setdefault("additionalProperties", False)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return schema


def call_claude_json(
    prompt: str,
    response_schema: Optional[dict] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    timeout_s: Optional[float] = None,
    effort: str = DEFAULT_EFFORT,
    org_id: Optional[int] = None,
) -> Any:
    """Call Claude and return the parsed JSON response.

    Raises RuntimeError if no API key is configured or the response is not
    usable (refusal, truncation), or the underlying anthropic SDK exception if
    the call itself fails.
    """
    key = api_key or get_anthropic_api_key(org_id)
    if not key:
        suffix = f" (or ANTHROPIC_API_KEY_{org_id})" if org_id is not None else ""
        raise RuntimeError(
            f"No Anthropic API key configured. Set the ANTHROPIC_API_KEY{suffix} environment variable."
        )

    model_name = model or get_anthropic_model(org_id)

    client = _client(key, timeout_s)

    output_config: dict = {"effort": effort}
    if response_schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": _strict_schema(response_schema)}
    else:
        prompt = f"{prompt}\n\nRespond with a single JSON value and nothing else."

    # Streamed so a large max_tokens (the bulk path) never trips the SDK's
    # long-request guard or an idle-connection timeout.
    with client.messages.stream(
        model=model_name,
        max_tokens=max_output_tokens or 16000,
        output_config=output_config,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        message = stream.get_final_message()

    if message.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined the request ({model_name}).")
    if message.stop_reason == "max_tokens":
        raise RuntimeError(
            f"Claude response truncated at max_tokens={max_output_tokens or 16000} ({model_name})."
        )

    text = "".join(block.text for block in message.content if block.type == "text").strip()
    if not text:
        raise RuntimeError(f"Claude returned no text ({model_name}, stop_reason={message.stop_reason}).")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Claude returned text that is not JSON ({model_name}): {text[:200]}") from exc


def parse_track_record_text_with_claude(text: str, org_id: Optional[int] = None) -> Optional[dict]:
    """Drop-in replacement for speedhive.utils.lap_analysis.parse_track_record_text,
    backed by the configured Claude model instead of a regex."""
    from speedhive.utils.llm_track_records import parse_track_record_text_llm

    def _call(prompt: str, schema: dict) -> Any:
        return call_claude_json(prompt, response_schema=schema, org_id=org_id)

    return parse_track_record_text_llm(text, _call)


def parse_track_records_bulk_with_claude(texts: List[str], org_id: Optional[int] = None) -> List[Optional[dict]]:
    """Bulk replacement: parses a list of announcement texts in chunked Claude
    calls (duplicates sent once) instead of one call per announcement. Returns
    a list aligned with `texts`: a record dict, None, or ParseFailed for texts
    whose chunk failed (not cached, retried next scan)."""
    from speedhive.utils.llm_track_records import parse_track_record_texts_llm_bulk

    def _call(prompt: str, schema: dict) -> Any:
        # One chunk (up to BULK_CHUNK_SIZE announcements) needs more room
        # than the per-item path, but far less than a whole org in one call.
        return call_claude_json(
            prompt,
            response_schema=schema,
            max_output_tokens=32000,
            timeout_s=300.0,
            org_id=org_id,
        )

    return parse_track_record_texts_llm_bulk(texts, _call)
