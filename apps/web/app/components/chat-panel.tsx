"use client";

import {
  ArrowUpRight,
  Copy,
  Database,
  ExternalLink,
  GitBranch,
  PanelLeftClose,
  PanelLeftOpen,
  PencilLine,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import { createPortal } from "react-dom";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import {
  apiError,
  CHAT_ASSISTANT_GREETING,
  CHAT_GREET_MESSAGE,
  copyTextToClipboard,
  findLastIndex,
  formatCell,
  humanizeKey,
  type ChatChart,
  type ChatLogPanel,
  type TraceMessage,
} from "@/app/lib/audit-agent";
import { ExportMenu } from "@/app/components/export-menu";
import { IconButton } from "@/app/components/common";

function MarkdownMessage({ text }: { text: string }) {
  return (
    <div className="message-markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}

function ChartCard({ chart }: { chart: ChatChart }) {
  const figure = chart.figure;
  const trace = figure?.data?.[0];
  const traceType = String(trace?.type ?? "bar");
  const layoutTitle = figure?.layout?.title;
  const title = chart.title ?? (typeof layoutTitle === "string" ? layoutTitle : layoutTitle?.text) ?? "Chart";

  if (!trace) return null;

  if (traceType === "pie") {
    const labels = Array.isArray(trace.labels) ? trace.labels.map(String) : [];
    const values = Array.isArray(trace.values) ? trace.values.map((value) => Number(value) || 0) : [];
    const total = Math.max(1, values.reduce((sum, value) => sum + value, 0));
    let start = 0;
    const segments = values.map((value, index) => {
      const end = start + (value / total) * 100;
      const color = ["#7d8cff", "#ee9a65", "#55c9a5", "#a58bfa", "#f2b183"][index % 5];
      const segment = `${color} ${start}% ${end}%`;
      start = end;
      return segment;
    });

    return (
      <div className="chat-attachment">
        <strong>{title}</strong>
        <div className="mini-pie-wrap">
          <div className="mini-pie" style={{ background: `conic-gradient(${segments.join(", ")})` }}>
            <span>{values.length}</span>
          </div>
          <div className="mini-pie-legend">
            {labels.map((label, index) => (
              <span key={`${label}-${index}`}>
                <i style={{ background: ["#7d8cff", "#ee9a65", "#55c9a5", "#a58bfa", "#f2b183"][index % 5] }} />
                {label}
              </span>
            ))}
          </div>
        </div>
      </div>
    );
  }

  const xValues = Array.isArray(trace.x) ? trace.x.map(String) : [];
  const yValues = Array.isArray(trace.y) ? trace.y.map((value) => Number(value) || 0) : [];
  const max = Math.max(1, ...yValues);
  if (!xValues.length || !yValues.length) return null;

  if (traceType === "line" || traceType === "scatter") {
    const width = 640;
    const height = 180;
    const points = yValues
      .map((value, index) => {
        const x = xValues.length < 2 ? width / 2 : (index * (width - 24)) / (xValues.length - 1) + 12;
        const y = height - 14 - (value / max) * (height - 30);
        return `${x},${y}`;
      })
      .join(" ");

    return (
      <div className="chat-attachment">
        <strong>{title}</strong>
        <div className="mini-chart">
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            <polyline points={points} fill="none" stroke="#8290ff" strokeWidth="2.5" />
          </svg>
        </div>
      </div>
    );
  }

  return (
    <div className="chat-attachment">
      <strong>{title}</strong>
      <div className="mini-bars">
        {xValues.map((label, index) => (
          <div className="mini-bar-row" key={`${label}-${index}`}>
            <div className="bar-label">
              <span>{label}</span>
              <strong>{formatCell(yValues[index])}</strong>
            </div>
            <div className="bar-track">
              <i style={{ width: `${(yValues[index] / max) * 100}%`, background: ["#7d8cff", "#a58bfa", "#ee9a65", "#55c9a5"][index % 4] }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function LogPanelCard({ panel }: { panel: ChatLogPanel }) {
  const rows = panel.rows ?? [];
  const columns = rows.length ? Object.keys(rows[0]) : [];
  const title = panel.title ?? "Logs";

  return (
    <div className="chat-attachment">
      <div className="chat-attachment-head">
        <strong>{title}</strong>
        <span>{panel.row_count ?? rows.length} rows</span>
      </div>
      {panel.sql && <pre className="chat-sql">{panel.sql}</pre>}
      {rows.length ? (
        <div className="chat-log-table-wrap">
          <table className="chat-log-table">
            <thead>
              <tr>
                {columns.map((column) => (
                  <th key={column}>{humanizeKey(column)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {columns.map((column) => (
                    <td key={column}>{formatCell(row[column])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="chart-empty">No log rows were returned.</div>
      )}
      <ExportMenu rows={rows} baseName="auditagent-fetched-logs" />
    </div>
  );
}

export function LogPanelModal({ panel, onClose }: { panel: ChatLogPanel; onClose: () => void }) {
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };

    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return createPortal(
    <div
      className="log-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section className="log-modal" role="dialog" aria-modal="true" aria-label={panel.title ?? "Fetched logs"}>
        <div className="log-modal-header">
          <div>
            <span className="eyebrow">FETCHED LOGS</span>
            <h2>{panel.title ?? "Logs"}</h2>
          </div>
          <IconButton label="Close fetched logs" onClick={onClose}>
            <X size={17} />
          </IconButton>
        </div>
        <LogPanelCard panel={panel} />
      </section>
    </div>,
    document.body,
  );
}

export function LogFileCard({ panel, onView }: { panel: ChatLogPanel; onView: () => void }) {
  const rows = panel.rows ?? [];
  return (
    <div className="log-file-card">
      <div className="log-file-icon">
        <Database size={18} />
      </div>
      <div className="log-file-info">
        <strong>{panel.title ?? "Fetched logs"}</strong>
        <span>3 formats · {panel.row_count ?? rows.length} rows</span>
      </div>
      <div className="log-file-actions">
        <button type="button" onClick={onView} disabled={!rows.length}>
          <ExternalLink size={13} /> View
        </button>
        <ExportMenu rows={rows} baseName="auditagent-fetched-logs" compact />
      </div>
    </div>
  );
}

export function TraceChatPanel({
  onOpenTrace,
  width,
  collapsed,
  selectedTraceId,
  selectedSpanId,
  onToggleCollapsed,
  onResizeStart,
}: {
  onOpenTrace: (traceId: string) => void;
  width: number;
  collapsed: boolean;
  selectedTraceId: string | null;
  selectedSpanId: string | null;
  onToggleCollapsed: () => void;
  onResizeStart: (event: React.PointerEvent<HTMLDivElement>) => void;
}) {
  const [messages, setMessages] = useState<TraceMessage[]>([CHAT_GREET_MESSAGE]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [openLogs, setOpenLogs] = useState<ChatLogPanel | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const editTextareaRef = useRef<HTMLTextAreaElement>(null);
  const threadId = useRef(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `thread-${Date.now()}`);
  const messageSeq = useRef(0);
  const requestSeq = useRef(0);
  const activeRequest = useRef<AbortController | null>(null);
  const copyTimer = useRef<number | null>(null);

  const makeMessageId = () => `local-${++messageSeq.current}`;

  useEffect(() => {
    return () => {
      if (copyTimer.current != null) window.clearTimeout(copyTimer.current);
      activeRequest.current?.abort();
    };
  }, []);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const maxHeight = 140;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, maxHeight);
    textarea.style.height = `${nextHeight}px`;
    textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [draft]);

  useEffect(() => {
    const textarea = editTextareaRef.current;
    if (!textarea) return;
    const maxHeight = 140;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, maxHeight);
    textarea.style.height = `${nextHeight}px`;
    textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [editDraft, editingMessageId]);

  useEffect(() => {
    if (!editingMessageId) return;
    const frame = window.requestAnimationFrame(() => {
      const textarea = editTextareaRef.current;
      textarea?.focus();
      if (textarea) textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    });

    return () => window.cancelAnimationFrame(frame);
  }, [editingMessageId]);

  const stopGeneration = () => {
    requestSeq.current += 1;
    activeRequest.current?.abort();
    activeRequest.current = null;
    setSending(false);
  };

  const copyMessage = async (message: TraceMessage) => {
    const copied = await copyTextToClipboard(message.text);
    if (!copied) {
      window.alert("Could not copy the message text.");
      return;
    }

    setCopiedMessageId(message.id);
    if (copyTimer.current != null) window.clearTimeout(copyTimer.current);
    copyTimer.current = window.setTimeout(
      () => setCopiedMessageId((current) => (current === message.id ? null : current)),
      1200,
    );
  };

  const retryMessage = async (assistantMessage: TraceMessage) => {
    if (sending || assistantMessage.role !== "assistant") return;
    const assistantIndex = messages.findIndex((message) => message.id === assistantMessage.id);
    if (assistantIndex < 0) return;
    const priorUserIndex = findLastIndex(messages.slice(0, assistantIndex), (message) => message.role === "user");
    if (priorUserIndex < 0) return;
    const priorUserMessage = messages[priorUserIndex];
    if (!priorUserMessage) return;
    await submitMessage(priorUserMessage.text, priorUserMessage.id);
  };

  const submitMessage = async (rawText: string, replaceMessageId?: string) => {
    const text = rawText.trim();
    if (!text) return;
    if (sending && !replaceMessageId) return;
    if (replaceMessageId && messages.findIndex((message) => message.id === replaceMessageId) < 0) return;

    const requestId = ++requestSeq.current;
    const controller = new AbortController();
    activeRequest.current = controller;

    if (replaceMessageId) {
      setOpenLogs(null);
      setMessages((items) => {
        const targetIndex = items.findIndex((message) => message.id === replaceMessageId);
        if (targetIndex < 0) return items;
        const next = items.slice(0, targetIndex + 1);
        next[targetIndex] = { ...next[targetIndex], text };
        return next;
      });
    } else {
      setDraft("");
      setMessages((items) => [...items, { id: makeMessageId(), role: "user", text }]);
    }

    setSending(true);
      try {
      const requestBody: Record<string, unknown> = {
        thread_id: threadId.current,
        message: text,
      };
      if (selectedTraceId) requestBody.selected_trace_id = selectedTraceId;
      if (selectedSpanId) requestBody.selected_span_id = selectedSpanId;

      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(requestBody),
        signal: controller.signal,
      });
      const raw = await response.text();
      if (requestSeq.current !== requestId) return;

      let payload: Record<string, any>;
      try {
        payload = raw ? JSON.parse(raw) : {};
      } catch {
        throw new Error(response.ok ? "The assistant returned an invalid response." : `Assistant request failed (${response.status}).`);
      }

      if (!response.ok) throw new Error(apiError(payload, "Assistant request failed."));

      setMessages((items) => [
        ...items,
        {
          id: makeMessageId(),
          role: "assistant",
          text: payload.answer,
          citations: payload.citations,
          traceId: payload.trace_id ?? undefined,
          chart: payload.chart ?? null,
          logPanel: payload.log_panel ?? null,
        },
      ]);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      if (requestSeq.current !== requestId) return;
      setMessages((items) => [
        ...items,
        {
          id: makeMessageId(),
          role: "assistant",
          text: error instanceof Error ? error.message : "Assistant request failed.",
        },
      ]);
    } finally {
      if (requestSeq.current === requestId) {
        activeRequest.current = null;
        setSending(false);
      }
    }
  };

  const startEdit = (message: TraceMessage) => {
    if (sending || message.role !== "user") return;
    setEditingMessageId(message.id);
    setEditDraft(message.text);
  };

  const cancelEdit = () => {
    setEditingMessageId(null);
    setEditDraft("");
  };

  const saveEdit = async () => {
    if (!editingMessageId) return;
    const messageId = editingMessageId;
    const text = editDraft;
    setEditingMessageId(null);
    setEditDraft("");
    await submitMessage(text, messageId);
  };

  const resetConversation = () => {
    stopGeneration();
    setMessages([{ id: makeMessageId(), role: "assistant", text: CHAT_ASSISTANT_GREETING }]);
    setDraft("");
    cancelEdit();
    setOpenLogs(null);
    setCopiedMessageId(null);
  };

  const renderMessage = (message: TraceMessage, index: number) => {
    const isEditing = editingMessageId === message.id;
    const canEdit = message.role === "user" && !sending && !isEditing;
    const canRetry = message.role === "assistant" && !sending && !editingMessageId && index > 0;

    return (
      <div className={`message ${message.role}`} key={message.id}>
        {message.role === "assistant" && (
          <div className="assistant-mini">
            <Sparkles size={11} />
          </div>
        )}
        <div className={`message-content ${message.role}`}>
          <div className={`message-bubble${isEditing ? " editing" : ""}`}>
            {isEditing ? (
              <>
                <textarea
                  ref={editTextareaRef}
                  className="message-editor"
                  value={editDraft}
                  onChange={(event) => setEditDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") {
                      event.preventDefault();
                      cancelEdit();
                    }
                    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                      event.preventDefault();
                      void saveEdit();
                    }
                  }}
                  rows={4}
                />
                <div className="message-edit-actions">
                  <button type="button" className="secondary-button" onClick={cancelEdit}>
                    Cancel
                  </button>
                  <button type="button" className="primary-button" onClick={() => void saveEdit()}>
                    Save and resend
                  </button>
                </div>
              </>
            ) : (
              <>
                {message.role === "assistant" ? (
                  <MarkdownMessage text={message.text} />
                ) : (
                  <div className="message-text">{message.text}</div>
                )}
                {message.chart && <ChartCard chart={message.chart} />}
                {message.logPanel && <LogFileCard panel={message.logPanel} onView={() => setOpenLogs(message.logPanel!)} />}
                {message.citations?.length ? (
                  <div className="evidence-card">
                    <div>
                      <span className="evidence-label">EVIDENCE</span>
                      <strong>{message.citations.join(" · ")}</strong>
                    </div>
                    <ArrowUpRight size={14} />
                  </div>
                ) : null}
                {message.traceId ? (
                  <button type="button" className="trace-link" onClick={() => onOpenTrace(message.traceId!)}>
                    <GitBranch size={12} /> Open chatbot trace {message.traceId}
                  </button>
                ) : null}
              </>
            )}
          </div>
          <div className={`message-actions ${message.role}`}>
            <button
              type="button"
              className={`message-action${copiedMessageId === message.id ? " copied" : ""}`}
              onClick={() => void copyMessage(message)}
              title={copiedMessageId === message.id ? "Copied" : "Copy message text"}
              aria-label={copiedMessageId === message.id ? "Copied message text" : "Copy message text"}
            >
              <Copy size={11} />
            </button>
            {message.role === "assistant" ? (
              <button
                type="button"
                className="message-action"
                onClick={() => void retryMessage(message)}
                title="Retry this response"
                aria-label="Retry this response"
                disabled={!canRetry}
              >
                <RotateCcw size={11} />
              </button>
            ) : canEdit ? (
              <button
                type="button"
                className="message-action"
                onClick={() => startEdit(message)}
                title="Edit message"
                aria-label="Edit message"
              >
                <PencilLine size={11} />
              </button>
            ) : null}
          </div>
        </div>
      </div>
    );
  };

  return (
    <aside className={`chat-panel ${collapsed ? "collapsed" : ""}`} style={{ ["--chat-panel-width" as string]: `${width}px` }}>
      <div className="chat-resize-handle" onPointerDown={collapsed ? undefined : onResizeStart} aria-hidden="true" />
      <div className="chat-header">
        <div className="chat-title">
          <div className="chat-icon">
            <Sparkles size={16} />
          </div>
          <div>
            <strong>Trace assistant</strong>
            <span>Database-aware investigation</span>
          </div>
        </div>
        <div className="chat-header-actions">
          <IconButton
            label={collapsed ? "Expand trace assistant" : "Collapse trace assistant"}
            onClick={onToggleCollapsed}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </IconButton>
          {!collapsed && (
            <IconButton label="Clear conversation" onClick={resetConversation}>
              <X size={16} />
            </IconButton>
          )}
        </div>
      </div>

      <div className="chat-messages">
        {messages.map(renderMessage)}
        {sending && (
          <div className="message assistant">
            <div className="assistant-mini">
              <RefreshCw size={11} className="spin" />
            </div>
            <div className="message-content assistant">
              <div className="message-bubble">Investigating live logs...</div>
            </div>
          </div>
        )}
      </div>

      <div className="chat-input">
        <textarea
          ref={textareaRef}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !sending && !editingMessageId) {
              event.preventDefault();
              void submitMessage(draft);
            }
          }}
          placeholder="Ask about your traces..."
          rows={1}
          disabled={sending && !editingMessageId}
        />
        <button
          type="button"
          aria-label={sending ? "Stop generating" : "Send message"}
          onClick={() => (sending ? stopGeneration() : void submitMessage(draft))}
          disabled={!sending && (!draft.trim() || Boolean(editingMessageId))}
        >
          {sending ? <Square size={12} /> : <Send size={15} />}
        </button>
      </div>
      <div className="chat-note">
        <ShieldCheck size={12} /> Responses use redacted project data
      </div>
      {openLogs && <LogPanelModal panel={openLogs} onClose={() => setOpenLogs(null)} />}
    </aside>
  );
}
