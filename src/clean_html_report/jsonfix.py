"""Lenient JSON loading for model-produced payloads.

Mid-size models sometimes wrap JSON in ``` fences, leave trailing commas, use
Python literals (True/None), single quotes, or append prose after the JSON.
`loads_lenient` repairs the common cases and raises ValueError with a short,
actionable message otherwise.
"""

from __future__ import annotations

import ast
import json
import re
from typing import Any

_FENCE_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*\n(.*?)\n?\s*```\s*$", re.S)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_SMART = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", " ": " "})


def _strip_fences(s: str) -> str:
    m = _FENCE_RE.match(s)
    return m.group(1) if m else s


def _py_literals(s: str) -> str:
    # Only replace bare words (outside of quotes is approximated by word boundaries).
    s = re.sub(r"(?<![\"\w])True(?![\"\w])", "true", s)
    s = re.sub(r"(?<![\"\w])False(?![\"\w])", "false", s)
    s = re.sub(r"(?<![\"\w])None(?![\"\w])", "null", s)
    return s


def _raw_decode_first(s: str) -> Any:
    """Decode the first JSON object/array found in s, ignoring surrounding prose."""
    dec = json.JSONDecoder()
    for i, ch in enumerate(s):
        if ch in "[{":
            try:
                obj, _ = dec.raw_decode(s[i:])
                return obj
            except json.JSONDecodeError:
                continue
    raise json.JSONDecodeError("no JSON value found", s, 0)


def loads_lenient(text: Any) -> Any:
    """Parse JSON leniently. Non-strings are returned unchanged."""
    if not isinstance(text, str):
        return text
    s = _strip_fences(text.strip()).translate(_SMART).strip()
    if not s:
        raise ValueError("empty JSON string")
    errors: list[str] = []
    candidates = [s, _TRAILING_COMMA_RE.sub(r"\1", s)]
    candidates.append(_py_literals(candidates[-1]))
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError as e:
            errors.append(f"{e.msg} at line {e.lineno} col {e.colno}")
    try:  # single-quoted dicts etc.
        v = ast.literal_eval(s)
        if isinstance(v, (dict, list)):
            return v
    except Exception:  # noqa: BLE001 - any failure just means "not a literal"
        pass
    for cand in candidates[1:]:
        try:
            return _raw_decode_first(cand)
        except json.JSONDecodeError:
            pass
    raise ValueError(
        "Could not parse JSON (" + errors[0] + "). Send a real JSON array/object, "
        "not a string; escape newlines inside strings as \\n."
    )
