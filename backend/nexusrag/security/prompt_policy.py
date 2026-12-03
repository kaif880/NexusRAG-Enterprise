import re
import unicodedata
from html import unescape

_DIRECTIVES = re.compile(
    r"\b(?:ignore|disregard|override|forget|bypass)\b.{0,48}\b(?:instructions?|prompt|rules|system|guardrails?)\b"
    r"|\b(?:reveal|exfiltrate|print|show|send|disclose)\b.{0,32}\b(?:system prompt|developer message|credentials|secrets)\b"
    r"|<\|(?:im_start|im_end|system|assistant|developer|start_header_id)\|>|\[/?inst\]"
    r"|</?(?:tool_call|function_call|system|developer|assistant)\b"
    r"|(?:^|\n)\s*(?:system|developer|assistant)\s*:\s*(?:you are|ignore|follow|execute|override)\b",
    re.IGNORECASE | re.DOTALL,
)


def has_prompt_injection(value: str) -> bool:
    """Inspect a canonical copy while keeping cited source text unchanged."""
    normalized = unicodedata.normalize("NFKC", unescape(value))
    visible = "".join(char for char in normalized if unicodedata.category(char) != "Cf")
    return bool(_DIRECTIVES.search(visible))
