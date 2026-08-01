"use client";

import { useEffect, useRef, useState, type PointerEvent } from "react";

import { AppSidebar, Topbar } from "@/app/components/common";
import { DashboardView } from "@/app/components/dashboard-view";
import { LogsView } from "@/app/components/logs-view";
import { TraceChatPanel } from "@/app/components/chat-panel";
import { type Page, type Span } from "@/app/lib/audit-agent";

export default function Home() {
  const [page, setPage] = useState<Page>("logs");
  const [collapsed, setCollapsed] = useState(false);
  const [connected, setConnected] = useState<boolean | null>(null);
  const [spans, setSpans] = useState<Span[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [logSearch, setLogSearch] = useState("");
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [chatWidth, setChatWidth] = useState(292);
  const chatResizeState = useRef<{ startX: number; startWidth: number } | null>(null);
  const selectedSpan = spans.find((span) => span.id === selectedId) ?? null;

  const beginChatResize = (event: PointerEvent<HTMLDivElement>) => {
    if (chatCollapsed) return;

    event.preventDefault();
    chatResizeState.current = { startX: event.clientX, startWidth: chatWidth };

    const onMove = (moveEvent: globalThis.PointerEvent) => {
      if (!chatResizeState.current) return;
      const nextWidth = Math.min(
        520,
        Math.max(260, chatResizeState.current.startWidth + (chatResizeState.current.startX - moveEvent.clientX)),
      );
      setChatWidth(nextWidth);
    };

    const stop = () => {
      chatResizeState.current = null;
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
  };

  useEffect(() => {
    fetch("/api/health")
      .then((response) => setConnected(response.ok))
      .catch(() => setConnected(false));
  }, []);

  return (
    <div
      className="app-shell"
      style={{
        ["--chat-panel-width" as string]: `${chatCollapsed ? 66 : chatWidth}px`,
        ["--sidebar-width" as string]: `${collapsed ? 69 : 232}px`,
      }}
    >
      <AppSidebar page={page} setPage={setPage} collapsed={collapsed} setCollapsed={setCollapsed} />
      <div className="app-main">
        <Topbar page={page} connected={connected} />
        <main className="content">
          {page === "logs" ? (
            <LogsView
              onDashboard={() => setPage("dashboard")}
              spans={spans}
              setSpans={setSpans}
              selectedId={selectedId}
              setSelectedId={setSelectedId}
              search={logSearch}
              setSearch={setLogSearch}
            />
          ) : (
            <DashboardView onLogs={() => setPage("logs")} />
          )}
        </main>
      </div>
      <TraceChatPanel
        onOpenTrace={setLogSearch}
        width={chatWidth}
        collapsed={chatCollapsed}
        selectedTraceId={selectedSpan?.trace_id ?? null}
        selectedSpanId={selectedSpan?.id ?? null}
        onToggleCollapsed={() => setChatCollapsed((value) => !value)}
        onResizeStart={beginChatResize}
      />
    </div>
  );
}
