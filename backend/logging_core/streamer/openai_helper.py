from typing import Any, Dict, Optional, Tuple

from backend.logging_core.utils import _estimate_cost

_TOOL_CALL_TYPES = {
    "function_call",
    "web_search_call",
    "file_search_call",
    "computer_call",
    "code_interpreter_call",
    "local_shell_call",
    "shell_call",
    "apply_patch_call",
    "image_generation_call",
    "mcp_call",
    "mcp_list_tools",
    "mcp_approval_request",
    "custom_tool_call",
    "tool_search_call",
}

_TOOL_OUTPUT_TYPES = {
    "function_call_output",
    "computer_call_output",
    "local_shell_call_output",
    "shell_call_output",
    "apply_patch_call_output",
    "mcp_approval_response",
    "custom_tool_call_output",
    "tool_search_output",
}

def _extract_stop_reason(response_map: Dict[str, Any]) -> Optional[str]:
    """
    Derive a normalised stop_reason from the top-level Response fields.
 
    status == "completed"  → "completed"
    status == "incomplete" → incomplete_details.reason  (e.g. "max_output_tokens", "content_filter")
    status == "failed"     → error.code
    status == "cancelled"  → "cancelled"
    """
    status = response_map.get("status")
    if status == "completed":
        return "completed"
    if status == "incomplete":
        details = response_map.get("incomplete_details") or {}
        if isinstance(details, dict):
            return details.get("reason", "incomplete")
        return "incomplete"
    if status == "failed":
        error = response_map.get("error") or {}
        if isinstance(error, dict):
            return error.get("code", "failed")
        return "failed"
    if isinstance(status, str):
        return status
    return None

def _parse_usage(usage_obj: Any) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    """
    Returns (input_tokens, output_tokens, total_tokens).
    Handles both dict and SDK Pydantic model objects.
    total_tokens is computed as input + output if the field is absent.
    """
    if usage_obj is None:
        return None, None, None
    if hasattr(usage_obj, "model_dump"):
        usage = usage_obj.model_dump()
    elif hasattr(usage_obj, "__dict__"):
        usage = vars(usage_obj)
    elif isinstance(usage_obj, dict):
        usage = usage_obj
    else:
        return None, None, None
 
    input_t  = usage.get("input_tokens")
    output_t = usage.get("output_tokens")
    total_t  = usage.get("total_tokens") or (
        (input_t or 0) + (output_t or 0) if (input_t is not None or output_t is not None) else None
    )
    return input_t, output_t, total_t

"""
Only standard flagship models are included, 
costs are calculated assuming that session has short context.
model: (input_cost_per_1m, output_cost_per_1m)
"""

OPENAI_MODELS_COST_PER_1M = { 
    "gpt-5.5": (5.00, 30.00),
    "gpt-5.5-pro": (30.00, 180.00),
    "gpt-5.4": (2.50, 15.00),
    "gpt-5.4-mini": (0.75, 4.50),
    "gpt-5.4-nano": (0.20, 1.25),
    "gpt-5.4-pro": (30.00, 180.00),

    "gpt-5.2": (1.75, 14.00),
    "gpt-5.2-pro": (21.00, 168.00),
    "gpt-5.1": (1.25, 10.00),
    "gpt-5": (1.25, 10.00),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-5-nano": (0.05, 0.40),
    "gpt-5-pro": (15.00, 120.00),

    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o-2024-05-13": (5.00, 15.00),

    "o4-mini": (1.10, 4.40),
    "o3": (2.00, 8.00),
    "o3-mini": (1.10, 4.40),
    "o3-pro": (20.00, 80.00),
    "o1": (15.00, 60.00),
    "o1-mini": (1.10, 4.40),
    "o1-pro": (150.00, 600.00),

    "gpt-4-turbo-2024-04-09": (10.00, 30.00),
    "gpt-4-0125-preview": (10.00, 30.00),
    "gpt-4-1106-preview": (10.00, 30.00),
    "gpt-4-1106-vision-preview": (10.00, 30.00),
    "gpt-4-0613": (30.00, 60.00),
    "gpt-4-0314": (30.00, 60.00),
    "gpt-4-32k": (60.00, 120.00),

    "gpt-3.5-turbo": (0.50, 1.50),
    "gpt-3.5-turbo-0125": (0.50, 1.50),
    "gpt-3.5-turbo-1106": (1.00, 2.00),
    "gpt-3.5-turbo-0613": (1.50, 2.00),
    "gpt-3.5-0301": (1.50, 2.00),
    "gpt-3.5-turbo-instruct": (1.50, 2.00),
    "gpt-3.5-turbo-16k-0613": (3.00, 4.00),

    "davinci-002": (2.00, 2.00),
    "babbage-002": (0.40, 0.40),
}

def _open_ai_estimate_cost(model, input_token, output_token):
    return _estimate_cost(model, input_token, output_token, OPENAI_MODELS_COST_PER_1M)









