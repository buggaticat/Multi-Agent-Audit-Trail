import json
from typing import Any, Dict, Optional

def _to_dict(obj: Any) -> Dict[str, Any]:
    """Coerce a Pydantic model, dataclass, or plain dict to a plain dict."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "__dict__"):
        return dict(vars(obj))
    return {}

def _parse_json_if_string(value: Any) -> Optional[Any]:
    """Attempt to JSON-decode a string. Returns None if not a string or invalid JSON."""
    if not isinstance(value, str):
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None

def _estimate_cost(
    model: Optional[str],
    input_tokens:  Optional[int],
    output_tokens: Optional[int],
    cost_table: Dict[str, tuple[int, int]]
) -> Optional[float]:
    if not model or input_tokens is None or output_tokens is None:
        return None
    for key, (in_price, out_price) in cost_table.items():
        if model.startswith(key):
            return round(
                (input_tokens * in_price + output_tokens * out_price) / 1_000_000, 8
            )
    return None