from dataclasses import dataclass, field
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from .tracer import AgentNode, Span, SpanError, SpanType, Tracer, tracer as _default_tracer


def _error_from_exception(exc: Exception) -> SpanError:
    return SpanError(message=str(exc), type=type(exc).__name__)


def _merge_metadata(span: Span, extra: Optional[Dict[str, Any]]) -> None:
    if not extra:
        return
    merged = dict(span.metadata or {})
    merged.update(extra)
    span.log(metadata=merged)


def _safe_end(span: Span) -> None:
    if span.ended_at is None:
        span.end()


@dataclass
class MultiAgentLoggingContext:
    workflow_name: str
    root_agent_span: Optional[Span] = None
    orchestration_metadata: Dict[str, Any] = field(default_factory=dict)
    orchestration_input_data: Optional[Dict[str, Any]] = None
    _agents_by_id: Dict[str, AgentNode] = field(default_factory=dict)
    _active_turn_spans: Dict[str, Span] = field(default_factory=dict)   # "{agent_id}:{turn_id}" -> span
    _handoff_spans: Dict[str, Span] = field(default_factory=dict)       # handoff_id -> span

    def _turn_key(self, agent_id: str, turn_id: str) -> str:
        return f"{agent_id}:{turn_id}"

    @property
    def root_span(self) -> Optional[Span]:
        """Backward-compatible alias for the root agent span."""
        return self.root_agent_span

    @root_span.setter
    def root_span(self, value: Optional[Span]) -> None:
        self.root_agent_span = value


class MultiAgentLogger:
    """
    Provider-neutral multi-agent orchestration logger.

    Request/response logging is delegated to the provider interceptor. Sharing
    this logger's Tracer with that interceptor connects its LLM and tool spans
    to the active agent turn.
    """

    def __init__(self, tracer_instance: Optional[Tracer] = None, provider: str = "anthropic"):
        # Use the configured singleton by default so agent turns and provider
        # streamer spans are delivered by the same sender.
        self.tracer = tracer_instance or _default_tracer
        self.provider = provider

    def start_orchestration(
        self,
        workflow_name: str,
        metadata: Optional[Dict[str, Any]] = None,
        input_data: Optional[Dict[str, Any]] = None,
    ) -> MultiAgentLoggingContext:
        # Orchestration is now metadata only. The first root agent turn starts
        # the actual trace root so the root agent, not a synthetic workflow
        # span, owns the trace.
        return MultiAgentLoggingContext(
            workflow_name=workflow_name,
            orchestration_metadata=metadata or {},
            orchestration_input_data=input_data,
        )

    def register_agent(self, context: MultiAgentLoggingContext, agent: AgentNode) -> AgentNode:
        context._agents_by_id[agent.agent_id] = agent
        return agent

    def create_and_register_agent(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        agent_name: str,
        role: str,
        model: str,
        parent_agent_id: Optional[str] = None,
        state: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AgentNode:
        return self.register_agent(
            context=context,
            agent=AgentNode(
                agent_id=agent_id,
                agent_name=agent_name,
                role=role,
                span_id="",
                model=model,
                parent_agent_id=parent_agent_id,
                state=state or {},
                metadata=metadata or {},
            ),
        )

    def start_agent_turn(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        turn_id: str,
        input_data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Span:
        agent = self._require_agent(context, agent_id)
        parent = self._resolve_turn_parent_span(context, agent)
        base_metadata = {
            "provider": self.provider,
            "workflow_name": context.workflow_name,
            "agent_id": agent.agent_id,
            "agent_name": agent.agent_name,
            "agent_role": agent.role,
            "turn_id": turn_id,
            "parent_agent_id": agent.parent_agent_id,
            **(context.orchestration_metadata or {}),
            **(agent.metadata or {}),
            **(metadata or {}),
        }
        if parent is None:
            turn_span = self.tracer.start_root_span(
                name=f"agent.{agent.agent_name}.turn",
                span_type=SpanType.FUNCTION,
                input_data=input_data or {"turn_id": turn_id},
                metadata=base_metadata,
                model=agent.model,
            )
            if context.root_agent_span is None:
                context.root_agent_span = turn_span
        else:
            turn_span = self.tracer.start_span(
                name=f"agent.{agent.agent_name}.turn",
                span_type=SpanType.FUNCTION,
                parent=parent,
                input_data=input_data or {"turn_id": turn_id},
                metadata=base_metadata,
                model=agent.model,
            )
        context._active_turn_spans[context._turn_key(agent_id, turn_id)] = turn_span
        agent.span_id = str(turn_span.span_id)
        return turn_span

    @contextmanager
    def agent_turn(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        turn_id: str,
        input_data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Span]:
        """Run a turn with automatic closure and active trace propagation.

        Wrapped or streaming model calls inside this block inherit this turn
        as their parent. A registered child agent also attaches to this turn
        when its ``parent_agent_id`` references ``agent_id``.
        """
        turn_span = self.start_agent_turn(
            context=context,
            agent_id=agent_id,
            turn_id=turn_id,
            input_data=input_data,
            metadata=metadata,
        )
        try:
            yield turn_span
        except Exception as exc:
            self.end_agent_turn(context, agent_id, turn_id, error=exc)
            raise
        else:
            self.end_agent_turn(context, agent_id, turn_id)

    def end_agent_turn(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        turn_id: str,
        output: Optional[Dict[str, Any]] = None,
        stop_reason: str = "completed",
        error: Optional[Exception] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Span]:
        turn_span = context._active_turn_spans.pop(context._turn_key(agent_id, turn_id), None)
        if turn_span is None:
            return None

        if error is not None:
            turn_span.log(error=_error_from_exception(error), stop_reason="error")
        else:
            turn_span.log(stop_reason=stop_reason, output=output or {})
        _merge_metadata(turn_span, metadata)
        _safe_end(turn_span)
        return turn_span

    def start_handoff(
        self,
        context: MultiAgentLoggingContext,
        handoff_id: str,
        from_agent_id: str,
        to_agent_id: str,
        reason: Optional[str] = None,
        input_data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Span:
        from_agent = self._require_agent(context, from_agent_id)
        to_agent = self._require_agent(context, to_agent_id)
        parent = self._resolve_latest_agent_turn_span(context, from_agent_id) or context.root_agent_span
        if parent is None:
            raise ValueError(f"Agent {from_agent_id} must have an active or root turn before starting a handoff.")

        handoff_span = self.tracer.start_span(
            name=f"handoff.{from_agent.agent_name}_to_{to_agent.agent_name}",
            span_type=SpanType.FUNCTION,
            parent=parent,
            input_data=input_data or {"reason": reason},
            metadata={
                "provider": self.provider,
                "workflow_name": context.workflow_name,
                "handoff_id": handoff_id,
                "handoff_reason": reason,
                "from_agent_id": from_agent_id,
                "to_agent_id": to_agent_id,
                "from_agent_name": from_agent.agent_name,
                "to_agent_name": to_agent.agent_name,
                **(metadata or {}),
            },
        )
        context._handoff_spans[handoff_id] = handoff_span
        return handoff_span

    def end_handoff(
        self,
        context: MultiAgentLoggingContext,
        handoff_id: str,
        output: Optional[Dict[str, Any]] = None,
        stop_reason: str = "completed",
        error: Optional[Exception] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Span]:
        handoff_span = context._handoff_spans.pop(handoff_id, None)
        if handoff_span is None:
            return None
        if error is not None:
            handoff_span.log(error=_error_from_exception(error), stop_reason="error")
        else:
            handoff_span.log(output=output or {}, stop_reason=stop_reason)
        _merge_metadata(handoff_span, metadata)
        _safe_end(handoff_span)
        return handoff_span

    def log_agent_error(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        error: Exception,
        turn_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        target: Optional[Span] = None
        if turn_id:
            target = context._active_turn_spans.get(context._turn_key(agent_id, turn_id))
        if target is None:
            target = self._resolve_latest_agent_turn_span(context, agent_id)
        if target is None:
            target = context.root_agent_span
        if target is None:
            raise ValueError(f"Agent {agent_id} is not active and no root agent span exists.")

        target.log(error=_error_from_exception(error), stop_reason="error")
        _merge_metadata(target, {"agent_id": agent_id, **(metadata or {})})

    def get_active_agent_parent_span(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
        turn_id: Optional[str] = None,
    ) -> Span:
        """
        Returns the parent span to run Anthropic calls under.

        If you call anthropic_streamer/interceptor while this span is current,
        those modules will handle LLM/tool content logging automatically.
        """
        if turn_id:
            span = context._active_turn_spans.get(context._turn_key(agent_id, turn_id))
            if span is not None:
                return span
        span = self._resolve_latest_agent_turn_span(context, agent_id) or context.root_agent_span
        if span is None:
            raise ValueError(f"Agent {agent_id} is not currently active in this orchestration context.")
        return span

    def finalize_orchestration(
        self,
        context: MultiAgentLoggingContext,
        output: Optional[Dict[str, Any]] = None,
        stop_reason: str = "completed",
        error: Optional[Exception] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Span]:
        for key, turn_span in list(context._active_turn_spans.items()):
            context._active_turn_spans.pop(key, None)
            if turn_span.ended_at is None:
                turn_span.log(stop_reason="cancelled")
                _safe_end(turn_span)

        for handoff_id, handoff_span in list(context._handoff_spans.items()):
            context._handoff_spans.pop(handoff_id, None)
            if handoff_span.ended_at is None:
                handoff_span.log(stop_reason="cancelled")
                _safe_end(handoff_span)

        root_span = context.root_agent_span
        if root_span is not None and root_span.ended_at is None:
            if error is not None:
                root_span.log(error=_error_from_exception(error), stop_reason="error")
            else:
                root_span.log(output=output or {}, stop_reason=stop_reason)
            _merge_metadata(root_span, metadata)
            _safe_end(root_span)
        return root_span

    def _require_agent(self, context: MultiAgentLoggingContext, agent_id: str) -> AgentNode:
        agent = context._agents_by_id.get(agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} is not registered in this orchestration context.")
        return agent

    def _resolve_turn_parent_span(
        self,
        context: MultiAgentLoggingContext,
        agent: AgentNode,
    ) -> Optional[Span]:
        if agent.parent_agent_id:
            parent = self._resolve_latest_agent_turn_span(context, agent.parent_agent_id)
            if parent is not None:
                return parent
            if context.root_agent_span is not None:
                return context.root_agent_span
            raise ValueError(
                f"Parent agent {agent.parent_agent_id} is not active and no root agent span exists."
            )
        return None

    def _resolve_latest_agent_turn_span(
        self,
        context: MultiAgentLoggingContext,
        agent_id: str,
    ) -> Optional[Span]:
        for key, turn_span in context._active_turn_spans.items():
            key_agent_id = key.split(":", 1)[0]
            if key_agent_id == agent_id and turn_span.ended_at is None:
                return turn_span
        return None
