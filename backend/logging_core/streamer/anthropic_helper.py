from typing import Any, Dict, Optional, Tuple

from backend.logging_core.utils import _estimate_cost, _to_dict

_RAW_EVENT_CLASS_TO_TYPE = {
    "RawMessageStartEvent": "message_start",
    "RawMessageDeltaEvent": "message_delta",
    "RawMessageStopEvent": "message_stop",
    "RawContentBlockStartEvent": "content_block_start",
    "RawContentBlockStopEvent": "content_block_stop",
}

_NON_TOOL_CONTENT_BLOCK_TYPES = {
    "text",
    "thinking",
    "redacted_thinking",
}

def _extract_stop_reason(response_map: Dict[str, Any]) -> Optional[str]:
    return response_map.get("stop_reason")

def _parse_usage(usage_obj: Any) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    if usage_obj is None:
        return None, None, None

    usage = _to_dict(usage_obj)
    input_t = usage.get("input_tokens")
    output_t = usage.get("output_tokens")
    total_t = usage.get("total_tokens") or (
        (input_t or 0) + (output_t or 0) if (input_t is not None or output_t is not None) else None
    )
    return input_t, output_t, total_t

def _stream_event_type(event: Any, event_map: Dict[str, Any]) -> Optional[str]:
    event_type = event_map.get("type") or getattr(event, "type", None)
    if isinstance(event_type, str):
        return event_type

    class_name = getattr(getattr(event, "__class__", None), "__name__", None)
    if isinstance(class_name, str):
        return _RAW_EVENT_CLASS_TO_TYPE.get(class_name)

    return None

def _is_tool_content_block(block_type: str) -> bool:
    return block_type not in _NON_TOOL_CONTENT_BLOCK_TYPES



ANTHROPIC_MODEL_COST_PER_1M = {
    "claude-fable-5": (10.00, 50.00),
    "claude-mythos-5": (10.00, 50.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-4-7": (5.00, 25.00),
    "claude-opus-4-6": (5.00, 25.00),
    "claude-opus-4-5-20251101": (5.00, 25.00),
    "claude-opus-4-1-20250805": (15.00, 75.00),
    "claude-opus-4-20250514": (15.00, 75.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-sonnet-4-5-20250929": (3.00, 15.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-haiku-4-5-20251001": (1.00, 5.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
}

def _anthropic_estimate_cost(model, input_token, output_token):
    return _estimate_cost(model, input_token, output_token, ANTHROPIC_MODEL_COST_PER_1M)

