"use client";

import {
  Activity,
  Bot,
  GitBranch,
  Layers3,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
  Zap,
} from "lucide-react";

import {
  formatUtcTimestamp,
  type Page,
  type SpanStatus,
} from "@/app/lib/audit-agent";

export function TimestampDisplay({ value }: { value: string | null }) {
  const parts = formatUtcTimestamp(value);
  if (!parts) return <span className="timestamp-empty">-</span>;

  return (
    <span className="timestamp-display" title={`${parts.date} ${parts.time} UTC`}>
      <span className="timestamp-date">{parts.date}</span>
      <span className="timestamp-time">{parts.time}</span>
    </span>
  );
}

export function IconButton({
  label,
  children,
  onClick,
  disabled = false,
}: {
  label: string;
  children: React.ReactNode;
  onClick?: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}

export function StatusBadge({ status }: { status: SpanStatus }) {
  return (
    <span className={`status ${status}`}>
      <span className="status-dot-small" />
      {status[0].toUpperCase() + status.slice(1)}
    </span>
  );
}

export function SpanIcon({ type }: { type: string }) {
  return type === "llm" ? <Sparkles size={12} /> : type === "tool" || type === "function" ? <Zap size={12} /> : type === "task" ? <GitBranch size={12} /> : <Bot size={12} />;
}

export function AppSidebar({
  page,
  setPage,
  collapsed,
  setCollapsed,
}: {
  page: Page;
  setPage: (page: Page) => void;
  collapsed: boolean;
  setCollapsed: (value: boolean) => void;
}) {
  return (
    <aside className={`sidebar ${collapsed ? "collapsed" : ""}`}>
      <div className="brand">
        <div className="brand-mark">
          <Activity size={17} />
        </div>
        {!collapsed && (
          <span>
            audit<span className="brand-accent">agent</span>
          </span>
        )}
      </div>

      <div className="side-label">{!collapsed && "NAVIGATE"}</div>

      <nav className="side-nav" aria-label="Primary navigation">
        <button
          type="button"
          className={`nav-item ${page === "logs" ? "active" : ""}`}
          onClick={() => setPage("logs")}
        >
          <Layers3 size={17} />
          <span>Logs</span>
          {page === "logs" && <span className="active-pill" />}
        </button>
        <button
          type="button"
          className={`nav-item ${page === "dashboard" ? "active" : ""}`}
          onClick={() => setPage("dashboard")}
        >
          <LayoutDashboard size={17} />
          <span>Dashboard</span>
          {page === "dashboard" && <span className="active-pill" />}
        </button>
      </nav>

      <div className="sidebar-bottom" />

      <IconButton
        label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        onClick={() => setCollapsed(!collapsed)}
      >
        {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
      </IconButton>
    </aside>
  );
}

export function Topbar({ page, connected }: { page: Page; connected: boolean | null }) {
  return (
    <header className="topbar">
      <div className="breadcrumbs">
        <span className="crumb-muted">AuditAgent</span>
        <span className="slash">/</span>
        <span>{page === "logs" ? "Logs" : "Dashboard"}</span>
      </div>
      <div className="top-actions">
        <div className={`status-dot ${connected === false ? "offline" : ""}`}>
          <span />
          {connected === null ? "Connecting..." : connected ? "Backend connected" : "Backend offline"}
        </div>
      </div>
    </header>
  );
}
