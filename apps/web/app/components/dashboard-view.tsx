"use client";

import {
  AlertCircle,
  ArrowUpRight,
  ChevronDown,
  Clock3,
  Database,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  Timer,
  Zap,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  apiError,
  downloadJson,
  EMPTY_COST_ANALYTICS,
  EMPTY_LLM_ANALYTICS,
  EMPTY_TOKEN_ANALYTICS,
  EMPTY_TOOL_ANALYTICS,
  EMPTY_TRACE_ANALYTICS,
  formatDuration,
  formatNumber,
  formatTokenBucketLabel,
  tokenRangeLabels,
  type CostAnalyticsWindow,
  type DashboardData,
  type TokenAnalyticsWindow,
  type TokenRange,
} from "@/app/lib/audit-agent";

function ActivityChart({ data }: { data: DashboardData["activity"] }) {
  const width = 650;
  const height = 150;
  const max = Math.max(1, ...data.map((item) => item.traces));
  const points = data
    .map((item, index) => `${data.length < 2 ? width / 2 : (index * width) / (data.length - 1)},${height - (item.traces / max) * (height - 8)}`)
    .join(" ");

  return (
    <div className="activity-chart">
      <div className="chart-y">
        <span>{max}</span>
        <span>{Math.round(max / 2)}</span>
        <span>0</span>
      </div>
      <div className="chart-content">
        <div className="grid-lines">
          <i />
          <i />
          <i />
        </div>
        {data.length ? (
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            <polyline points={points} fill="none" stroke="#8290ff" strokeWidth="2.5" />
          </svg>
        ) : (
          <div className="chart-empty">No trace activity</div>
        )}
        <div className="chart-x">
          <span>{data[0] ? new Date(data[0].bucket).toLocaleString() : ""}</span>
          <span>{data.at(-1) ? new Date(data.at(-1)!.bucket).toLocaleString() : ""}</span>
        </div>
      </div>
    </div>
  );
}

function CostChart({ data }: { data: DashboardData["cost_by_model"] }) {
  const max = Math.max(1, ...data.map((item) => item.cost_usd));
  return (
    <div className="bar-chart">
      {data.length ? (
        data.map((item, index) => (
          <div className="bar-row" key={item.model}>
            <div className="bar-label">
              <span>{item.model}</span>
              <strong>${item.cost_usd.toFixed(4)}</strong>
            </div>
            <div className="bar-track">
              <i style={{ width: `${(item.cost_usd / max) * 100}%`, background: ["#7d8cff", "#a58bfa", "#ee9a65", "#55c9a5"][index % 4] }} />
            </div>
          </div>
        ))
      ) : (
        <div className="chart-empty">No model costs recorded</div>
      )}
    </div>
  );
}

type TokenChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
};

function TokenUsageChart({ data, range }: { data: TokenAnalyticsWindow["series"]; range: TokenRange }) {
  const width = 650;
  const height = 180;
  const max = Math.max(1, ...data.map((item) => item.total_tokens));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<TokenChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 160;
    const tooltipHeight = 92;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return (
    <div className="token-chart">
      <div className="chart-y">
        <span>{formatNumber(max)}</span>
        <span>{formatNumber(Math.round(max / 2))}</span>
        <span>0</span>
      </div>
      <div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}>
        <div className="grid-lines">
          <i />
          <i />
          <i />
        </div>
        {data.length ? (
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            {data.map((item, index) => {
              const x = index * step + (step - barWidth) / 2;
              const inputHeight = (item.input_tokens / max) * chartHeight;
              const outputHeight = (item.output_tokens / max) * chartHeight;
              const totalHeight = Math.max(1, inputHeight + outputHeight);
              const inputY = height - 12 - inputHeight;
              const outputY = height - 12 - inputHeight - outputHeight;
              const tooltip = placeTooltip(x + barWidth, Math.min(inputY, outputY));
              return (
                <g
                  key={item.bucket}
                  onMouseEnter={() =>
                    setHovered({
                      index,
                      left: tooltip.left,
                      top: tooltip.top,
                      bucket: item.bucket,
                      input_tokens: item.input_tokens,
                      output_tokens: item.output_tokens,
                      total_tokens: item.total_tokens,
                    })
                  }
                  onMouseMove={() =>
                    setHovered({
                      index,
                      left: tooltip.left,
                      top: tooltip.top,
                      bucket: item.bucket,
                      input_tokens: item.input_tokens,
                      output_tokens: item.output_tokens,
                      total_tokens: item.total_tokens,
                    })
                  }
                >
                  <rect x={x} y={inputY} width={barWidth} height={inputHeight} fill="#7d8cff" rx="2" />
                  <rect x={x} y={outputY} width={barWidth} height={outputHeight} fill="#ee9a65" rx="2" />
                  <rect x={x} y={height - 12 - totalHeight} width={barWidth} height={Math.max(1, totalHeight)} fill="transparent" pointerEvents="all" />
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty">No token activity</div>
        )}
        {hovered && (
          <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}>
            <strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong>
            <span>
              <i className="legend-blue" />
              Input <b>{formatNumber(hovered.input_tokens)}</b>
            </span>
            <span>
              <i className="legend-orange" />
              Output <b>{formatNumber(hovered.output_tokens)}</b>
            </span>
            <span>
              <i className="legend-total" />
              Total <b>{formatNumber(hovered.total_tokens)}</b>
            </span>
          </div>
        )}
        <div className="chart-x">
          <span>{xAxis[0]}</span>
          <span>{xAxis[1]}</span>
        </div>
      </div>
    </div>
  );
}

type CostChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  cost_usd: number;
};

function CostUsageChart({ data, range }: { data: CostAnalyticsWindow["series"]; range: TokenRange }) {
  const width = 650;
  const height = 180;
  const max = Math.max(0.0001, ...data.map((item) => item.cost_usd));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<CostChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 145;
    const tooltipHeight = 64;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return (
    <div className="token-chart cost-chart">
      <div className="chart-y">
        <span>{`$${max.toFixed(4)}`}</span>
        <span>{`$${(max / 2).toFixed(4)}`}</span>
        <span>$0</span>
      </div>
      <div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}>
        <div className="grid-lines">
          <i />
          <i />
          <i />
        </div>
        {data.length ? (
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            {data.map((item, index) => {
              const x = index * step + (step - barWidth) / 2;
              const barHeight = (item.cost_usd / max) * chartHeight;
              const y = height - 12 - barHeight;
              const tooltip = placeTooltip(x + barWidth, y);
              return (
                <g
                  key={item.bucket}
                  onMouseEnter={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, cost_usd: item.cost_usd })}
                  onMouseMove={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, cost_usd: item.cost_usd })}
                >
                  <rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill="#55c9a5" rx="2" />
                  <rect x={x} y={height - 12 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" />
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty">No cost activity</div>
        )}
        {hovered && (
          <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}>
            <strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong>
            <span>
              <i className="legend-cost" />
              Cost <b>${hovered.cost_usd.toFixed(4)}</b>
            </span>
          </div>
        )}
        <div className="chart-x">
          <span>{xAxis[0]}</span>
          <span>{xAxis[1]}</span>
        </div>
      </div>
    </div>
  );
}

type TrendChartHover = {
  index: number;
  left: string;
  top: string;
  bucket: string;
  value: number;
};

function TrendChart({
  data,
  range,
  emptyLabel,
  color,
  formatValue,
}: {
  data: { bucket: string; value: number }[];
  range: TokenRange;
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
}) {
  const width = 650;
  const height = 210;
  const max = Math.max(1, ...data.map((item) => item.value));
  const chartHeight = height - 34;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<TrendChartHover | null>(null);

  return (
    <div style={{ display: "flex", height: 198 }}>
      <div className="chart-y">
        <span>{formatValue(max)}</span>
        <span>{formatValue(max / 2)}</span>
        <span>{formatValue(0)}</span>
      </div>
      <div className="chart-content" onMouseLeave={() => setHovered(null)}>
        <div className="grid-lines">
          <i />
          <i />
          <i />
        </div>
        {data.length ? (
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            {data.map((item, index) => {
              const x = index * step + (step - barWidth) / 2;
              const valueHeight = (item.value / max) * chartHeight;
              const y = height - 12 - valueHeight;
              const tooltipLeft = Math.min(100 - 24, ((x + barWidth + 12) / width) * 100);
              const tooltipTop = Math.max(8, ((y - 14) / height) * 100);
              return (
                <g
                  key={item.bucket}
                  onMouseEnter={() =>
                    setHovered({
                      index,
                      left: `${tooltipLeft}%`,
                      top: `${tooltipTop}%`,
                      bucket: item.bucket,
                      value: item.value,
                    })
                  }
                  onMouseMove={() =>
                    setHovered({
                      index,
                      left: `${tooltipLeft}%`,
                      top: `${tooltipTop}%`,
                      bucket: item.bucket,
                      value: item.value,
                    })
                  }
                >
                  <rect x={x} y={y} width={barWidth} height={Math.max(1, valueHeight)} fill={color} rx="2" />
                  <rect x={x} y={height - 12 - Math.max(1, valueHeight)} width={barWidth} height={Math.max(1, valueHeight)} fill="transparent" pointerEvents="all" />
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty">{emptyLabel}</div>
        )}
        {hovered && (
          <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}>
            <strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong>
            <span>
              <i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />
              Value <b>{formatValue(hovered.value)}</b>
            </span>
          </div>
        )}
        <div className="chart-x">
          <span>{xAxis[0]}</span>
          <span>{xAxis[1]}</span>
        </div>
      </div>
    </div>
  );
}

type BarChartHover = {
  index: number;
  left: number;
  top: number;
  bucket: string;
  value: number;
};

function MetricBarChart({
  data,
  range,
  emptyLabel,
  color,
  formatValue,
  label,
}: {
  data: { bucket: string; value: number }[];
  range: TokenRange;
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
  label: string;
}) {
  const width = 650;
  const height = 180;
  const max = Math.max(1, ...data.map((item) => item.value));
  const chartHeight = height - 24;
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(7, Math.min(24, step * 0.62));
  const xAxis = data.length ? [formatTokenBucketLabel(data[0].bucket, range), formatTokenBucketLabel(data.at(-1)!.bucket, range)] : ["", ""];
  const [hovered, setHovered] = useState<BarChartHover | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const placeTooltip = (barCenterX: number, barTopY: number) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return { left: 0, top: 0 };
    const tooltipWidth = 162;
    const tooltipHeight = 64;
    const anchorX = (barCenterX / width) * rect.width;
    const anchorY = (barTopY / height) * rect.height;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > rect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(rect.height - tooltipHeight - 8, anchorY - 12));
    return { left, top };
  };

  return (
    <div style={{ display: "flex", height: 172 }}>
      <div className="chart-y">
        <span>{formatValue(max)}</span>
        <span>{formatValue(max / 2)}</span>
        <span>{formatValue(0)}</span>
      </div>
      <div className="chart-content" ref={chartRef} onMouseLeave={() => setHovered(null)}>
        <div className="grid-lines">
          <i />
          <i />
          <i />
        </div>
        {data.length ? (
          <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
            {data.map((item, index) => {
              const x = index * step + (step - barWidth) / 2;
              const barHeight = (item.value / max) * chartHeight;
              const y = height - 12 - barHeight;
              const tooltip = placeTooltip(x + barWidth, y);
              return (
                <g
                  key={item.bucket}
                  onMouseEnter={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, value: item.value })}
                  onMouseMove={() => setHovered({ index, left: tooltip.left, top: tooltip.top, bucket: item.bucket, value: item.value })}
                >
                  <rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill={color} rx="2" />
                  <rect x={x} y={height - 12 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" />
                </g>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty">{emptyLabel}</div>
        )}
        {hovered && (
          <div className="chart-tooltip" style={{ left: hovered.left, top: hovered.top }}>
            <strong>{formatTokenBucketLabel(hovered.bucket, range)}</strong>
            <span>
              <i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />
              {label} <b>{formatValue(hovered.value)}</b>
            </span>
          </div>
        )}
        <div className="chart-x">
          <span>{xAxis[0]}</span>
          <span>{xAxis[1]}</span>
        </div>
      </div>
    </div>
  );
}

type ToolBarChartHover = {
  index: number;
  left: number;
  top: number;
  tool_name: string;
  value: number;
};

function ToolMetricBarChart({
  data,
  emptyLabel,
  color,
  formatValue,
  label,
}: {
  data: { tool_name: string; value: number }[];
  emptyLabel: string;
  color: string;
  formatValue: (value: number) => string;
  label: string;
}) {
  const width = 650;
  const height = 210;
  const chartRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<ToolBarChartHover | null>(null);
  const max = Math.max(1, ...data.map((item) => item.value));
  const step = data.length ? width / data.length : width;
  const barWidth = Math.max(14, Math.min(52, step * 0.52));
  const chartHeight = height - 44;

  const updateHover = (barLeftX: number, barTopY: number, item: { tool_name: string; value: number }, index: number) => {
    const chartRect = chartRef.current?.getBoundingClientRect();
    if (!chartRect) return;
    const anchorX = (barLeftX / width) * chartRect.width;
    const anchorY = (barTopY / height) * chartRect.height;
    const tooltipWidth = 182;
    const tooltipHeight = 70;
    const nextLeft = anchorX + 14;
    const left = nextLeft + tooltipWidth > chartRect.width ? Math.max(8, anchorX - tooltipWidth - 14) : nextLeft;
    const top = Math.max(8, Math.min(chartRect.height - tooltipHeight - 8, anchorY - tooltipHeight / 2));
    setHovered({ index, left, top, tool_name: item.tool_name, value: item.value });
  };

  return (
    <div className="tool-chart" ref={chartRef} onMouseLeave={() => setHovered(null)}>
      <div style={{ display: "flex", height: 198 }}>
        <div className="chart-y">
          <span>{formatValue(max)}</span>
          <span>{formatValue(max / 2)}</span>
          <span>{formatValue(0)}</span>
        </div>
        <div className="chart-content tool-chart-content">
          {data.length ? (
            <>
              <div className="grid-lines">
                <i />
                <i />
                <i />
              </div>
              <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
                {data.map((item, index) => {
                  const x = index * step + (step - barWidth) / 2;
                  const barHeight = (item.value / max) * chartHeight;
                  const y = height - 38 - barHeight;
                  return (
                    <g
                      key={item.tool_name}
                      onMouseEnter={() => updateHover(x + barWidth, y, item, index)}
                      onMouseMove={() => updateHover(x + barWidth, y, item, index)}
                    >
                      <rect x={x} y={y} width={barWidth} height={Math.max(1, barHeight)} fill={color} rx="2" />
                      <rect x={x} y={height - 38 - Math.max(1, barHeight)} width={barWidth} height={Math.max(1, barHeight)} fill="transparent" pointerEvents="all" />
                      <title>{item.tool_name}</title>
                    </g>
                  );
                })}
              </svg>
              <div className="tool-axis" style={{ gridTemplateColumns: `repeat(${data.length}, minmax(0, 1fr))` }}>
                {data.map((item) => (
                  <span key={item.tool_name} title={item.tool_name}>
                    {item.tool_name}
                  </span>
                ))}
              </div>
            </>
          ) : (
            <div className="chart-empty">{emptyLabel}</div>
          )}
          {hovered && (
            <div className="chart-tooltip tool-tooltip" style={{ left: hovered.left, top: hovered.top }}>
              <strong>{hovered.tool_name}</strong>
              <span>
                <i style={{ display: "inline-block", width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />
                {label} <b>{formatValue(hovered.value)}</b>
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Reliability({ data }: { data: DashboardData["reliability"] }) {
  const total = data.success + data.error + data.running;
  const percent = total ? (data.success / total) * 100 : 0;
  const successEnd = total ? (data.success / total) * 100 : 0;
  const errorEnd = total ? ((data.success + data.error) / total) * 100 : 0;

  return (
    <div className="donut-wrap">
      <div
        className="donut"
        style={{
          background: `conic-gradient(#7d8cff 0 ${successEnd}%, #ee9a65 ${successEnd}% ${errorEnd}%, #e5bd63 ${errorEnd}% 100%)`,
        }}
      >
        <div className="donut-center">
          <strong>{percent.toFixed(1)}%</strong>
          <span>success</span>
        </div>
      </div>
      <div className="donut-legend">
        <span>
          <i className="legend-blue" />
          Completed <strong>{formatNumber(data.success)}</strong>
        </span>
        <span>
          <i className="legend-orange" />
          Errors <strong>{formatNumber(data.error)}</strong>
        </span>
        <span>
          <i className="legend-running" />
          Running <strong>{formatNumber(data.running)}</strong>
        </span>
      </div>
    </div>
  );
}

function Kpi({ title, value, delta, icon }: { title: string; value: string; delta?: number | null; icon: React.ReactNode }) {
  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <span>{title}</span>
        <span className="kpi-icon">{icon}</span>
      </div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-bottom">
        <span className={`delta ${(delta ?? 0) >= 0 ? "positive" : "negative"}`}>{delta == null ? "No prior data" : `${delta >= 0 ? "+" : ""}${delta.toFixed(1)}%`}</span>
        <span>{delta == null ? "" : "vs. previous period"}</span>
      </div>
    </div>
  );
}

function CostAndTokensCard({
  tokenData,
  costData,
  range,
  setRange,
}: {
  tokenData: DashboardData["token_analytics"];
  costData: DashboardData["cost_analytics"];
  range: TokenRange;
  setRange: (value: TokenRange) => void;
}) {
  const tokenWindow = tokenData[range];
  const costWindow = costData[range];

  return (
    <section className="analytics-card token-card dashboard-card-shell">
      <div className="card-heading dashboard-card-heading">
        <div>
          <h2>Tokens & Cost</h2>
          <p>Input, output, total tokens, and cost aggregated from the database.</p>
        </div>
        <div className="range-tabs">
          {(["1h", "1d", "1m"] as TokenRange[]).map((value) => (
            <button key={value} type="button" className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)}>
              {tokenRangeLabels[value]}
            </button>
          ))}
        </div>
      </div>
      <div className="token-summary">
        <div className="token-metric input">
          <span>Input tokens</span>
          <strong>{formatNumber(tokenWindow.summary.input_tokens)}</strong>
        </div>
        <div className="token-metric output">
          <span>Output tokens</span>
          <strong>{formatNumber(tokenWindow.summary.output_tokens)}</strong>
        </div>
        <div className="token-metric total">
          <span>Total tokens</span>
          <strong>{formatNumber(tokenWindow.summary.total_tokens)}</strong>
        </div>
      </div>
      <div className="token-legend">
        <span>
          <i className="legend-blue" />
          Input
        </span>
        <span>
          <i className="legend-orange" />
          Output
        </span>
        <span>
          <i className="legend-total" />
          Total
        </span>
      </div>
      <div className="dashboard-chart-block">
        <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
          <div>
            <h3>Tokens</h3>
            <p>Bucketed input, output, and total token usage over the selected window.</p>
          </div>
        </div>
        <TokenUsageChart data={tokenWindow.series} range={range} />
      </div>
      <div className="cost-section">
        <div className="card-heading dashboard-card-heading dashboard-card-heading--compact cost-heading">
          <div>
            <h3>Cost</h3>
            <p>Bucketed spend over the same time window.</p>
          </div>
          <div className="cost-summary">
            <span>Total cost</span>
            <strong>${costWindow.summary.cost_usd.toFixed(4)}</strong>
          </div>
        </div>
        <div className="token-legend cost-legend">
          <span>
            <i className="legend-cost" />
            Cost
          </span>
        </div>
        <CostUsageChart data={costWindow.series} range={range} />
      </div>
    </section>
  );
}

function TraceAnalyticsCard({
  traceData,
  range,
  setRange,
}: {
  traceData: DashboardData["trace_analytics"];
  range: TokenRange;
  setRange: (value: TokenRange) => void;
}) {
  const window = traceData[range];
  const traceSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.trace_count }));
  const latencySeries = window.series.map((item) => ({ bucket: item.bucket, value: item.avg_latency_ms }));
  const errorSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.error_rate }));

  return (
    <section className="analytics-card trace-card dashboard-card-shell">
      <div className="card-heading dashboard-card-heading">
        <div>
          <h2>Traces</h2>
          <p>Trace count, average latency, and error rate over the selected window.</p>
        </div>
        <div className="range-tabs">
          {(["1h", "1d", "1m"] as TokenRange[]).map((value) => (
            <button key={value} type="button" className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)}>
              {tokenRangeLabels[value]}
            </button>
          ))}
        </div>
      </div>
      <div className="dashboard-subgrid trace-grid">
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Trace count</h3>
              <p>Traces started in each bucket.</p>
            </div>
          </div>
          <TrendChart data={traceSeries} range={range} emptyLabel="No traces recorded" color="#8290ff" formatValue={formatNumber} />
        </div>
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Average latency</h3>
              <p>Average completed trace duration.</p>
            </div>
          </div>
          <TrendChart data={latencySeries} range={range} emptyLabel="No trace latency data" color="#ee9a65" formatValue={formatDuration} />
        </div>
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Error rate</h3>
              <p>Share of traces ending in an error state.</p>
            </div>
          </div>
          <TrendChart data={errorSeries} range={range} emptyLabel="No trace error data" color="#e5bd63" formatValue={(value) => `${value.toFixed(1)}%`} />
        </div>
      </div>
    </section>
  );
}

function LlmAnalyticsCard({
  llmData,
  range,
  setRange,
}: {
  llmData: DashboardData["llm_analytics"];
  range: TokenRange;
  setRange: (value: TokenRange) => void;
}) {
  const window = llmData[range];
  const callSeries = window.series.map((item) => ({ bucket: item.bucket, value: item.call_count }));
  const latencySeries = window.series.map((item) => ({ bucket: item.bucket, value: item.avg_latency_ms }));

  return (
    <section className="analytics-card llm-card dashboard-card-shell">
      <div className="card-heading dashboard-card-heading">
        <div>
          <h2>LLM Calls</h2>
          <p>LLM span volume and average latency over the selected window.</p>
        </div>
        <div className="range-tabs">
          {(["1h", "1d", "1m"] as TokenRange[]).map((value) => (
            <button key={value} type="button" className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)}>
              {tokenRangeLabels[value]}
            </button>
          ))}
        </div>
      </div>
      <div className="llm-summary">
        <div className="llm-metric">
          <span>Call count</span>
          <strong>{formatNumber(window.summary.call_count)}</strong>
        </div>
        <div className="llm-metric">
          <span>Average latency</span>
          <strong>{formatDuration(window.summary.avg_latency_ms)}</strong>
        </div>
      </div>
      <div className="llm-grid">
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Call count</h3>
              <p>LLM spans recorded in each bucket.</p>
            </div>
          </div>
          <MetricBarChart data={callSeries} range={range} emptyLabel="No LLM calls recorded" color="#7d8cff" formatValue={formatNumber} label="Calls" />
        </div>
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Average latency</h3>
              <p>Average duration of LLM spans in each bucket.</p>
            </div>
          </div>
          <MetricBarChart data={latencySeries} range={range} emptyLabel="No LLM latency data" color="#ee9a65" formatValue={formatDuration} label="Latency" />
        </div>
      </div>
    </section>
  );
}

function ToolAnalyticsCard({
  toolData,
  range,
  setRange,
}: {
  toolData: DashboardData["tool_analytics"];
  range: TokenRange;
  setRange: (value: TokenRange) => void;
}) {
  const window = toolData[range];
  const runSeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.run_count }));
  const errorSeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.error_rate }));
  const latencySeries = window.series.map((item) => ({ tool_name: item.tool_name, value: item.avg_latency_ms }));

  return (
    <section className="analytics-card tool-card dashboard-card-shell">
      <div className="card-heading dashboard-card-heading">
        <div>
          <h2>Tools</h2>
          <p>Top 5 tools by run count, with error rate and average latency over the selected window.</p>
        </div>
        <div className="range-tabs">
          {(["1h", "1d", "1m"] as TokenRange[]).map((value) => (
            <button key={value} type="button" className={range === value ? "range-tab active" : "range-tab"} onClick={() => setRange(value)}>
              {tokenRangeLabels[value]}
            </button>
          ))}
        </div>
      </div>
      <div className="tool-grid dashboard-subgrid">
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Tool run counts</h3>
              <p>Top 5 tools in the selected window, ranked by total runs.</p>
            </div>
          </div>
          <ToolMetricBarChart data={runSeries} emptyLabel="No tool runs recorded" color="#7d8cff" formatValue={formatNumber} label="Runs" />
        </div>
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Error rate</h3>
              <p>Share of tool spans that ended with an error.</p>
            </div>
          </div>
          <ToolMetricBarChart data={errorSeries} emptyLabel="No tool error data" color="#e5bd63" formatValue={(value) => `${value.toFixed(1)}%`} label="Error rate" />
        </div>
        <div className="llm-metric-card dashboard-metric-card">
          <div className="card-heading dashboard-card-heading dashboard-card-heading--compact">
            <div>
              <h3>Average latency</h3>
              <p>Average tool duration in the selected window.</p>
            </div>
          </div>
          <ToolMetricBarChart data={latencySeries} emptyLabel="No tool latency data" color="#ee9a65" formatValue={formatDuration} label="Latency" />
        </div>
      </div>
    </section>
  );
}

function KpiRow({ data }: { data: DashboardData["kpis"] | undefined }) {
  return (
    <div className="kpi-grid">
      <Kpi title="Total traces" value={formatNumber(data?.total_traces ?? 0)} delta={data?.deltas.total_traces} icon={<GitBranch size={16} />} />
      <Kpi title="Success rate" value={`${(data?.success_rate ?? 0).toFixed(1)}%`} delta={data?.deltas.success_rate} icon={<ShieldCheck size={16} />} />
      <Kpi title="Total cost" value={`$${(data?.total_cost_usd ?? 0).toFixed(4)}`} delta={data?.deltas.total_cost_usd} icon={<Zap size={16} />} />
      <Kpi title="Root p95 latency" value={formatDuration(data?.root_p95_duration_ms ?? 0)} icon={<Timer size={16} />} />
    </div>
  );
}

export function DashboardView({ onLogs }: { onLogs: () => void }) {
  const [period, setPeriod] = useState("24h");
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [tokenRange, setTokenRange] = useState<TokenRange>("1d");
  const [traceRange, setTraceRange] = useState<TokenRange>("1d");
  const [llmRange, setLlmRange] = useState<TokenRange>("1d");
  const [toolRange, setToolRange] = useState<TokenRange>("1d");

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");

    fetch(`/api/dashboard?period=${period}`, { signal: controller.signal })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(apiError(payload, "Could not load dashboard."));
        setData(payload);
      })
      .catch((cause) => {
        if (!(cause instanceof DOMException && cause.name === "AbortError")) {
          setError(cause instanceof Error ? cause.message : "Could not load dashboard.");
        }
      })
      .finally(() => setLoading(false));

    return () => controller.abort();
  }, [period]);

  const kpi = data?.kpis;

  return (
    <>
      <div className="page-heading dashboard-heading">
        <div>
          <div className="eyebrow">OVERVIEW</div>
          <h1>Dashboard</h1>
          <p>Database-backed agent performance for the selected period.</p>
        </div>
        <div className="heading-actions">
          <button type="button" className="secondary-button" onClick={() => data && downloadJson("auditagent-dashboard.json", data)} disabled={!data}>
            <Database size={14} /> Export report
          </button>
          <button type="button" className="primary-button" onClick={onLogs}>
            <GitBranch size={14} /> Open logs
          </button>
        </div>
      </div>

      <div className="dashboard-filters">
        <div className="select-wrap">
          <Clock3 size={15} />
          <select value={period} onChange={(event) => setPeriod(event.target.value)}>
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
          </select>
          <ChevronDown size={14} />
        </div>
        {loading && <RefreshCw size={14} className="spin" />}
      </div>

      {error && (
        <div className="api-error">
          <AlertCircle size={15} />
          {error}
        </div>
      )}

      <KpiRow data={kpi} />

      <CostAndTokensCard tokenData={data?.token_analytics ?? EMPTY_TOKEN_ANALYTICS} costData={data?.cost_analytics ?? EMPTY_COST_ANALYTICS} range={tokenRange} setRange={setTokenRange} />

      <TraceAnalyticsCard traceData={data?.trace_analytics ?? EMPTY_TRACE_ANALYTICS} range={traceRange} setRange={setTraceRange} />

      <LlmAnalyticsCard llmData={data?.llm_analytics ?? EMPTY_LLM_ANALYTICS} range={llmRange} setRange={setLlmRange} />

      <ToolAnalyticsCard toolData={data?.tool_analytics ?? EMPTY_TOOL_ANALYTICS} range={toolRange} setRange={setToolRange} />

      <div className="dashboard-grid">
        <section className="analytics-card activity-card">
          <div className="card-heading">
            <div>
              <h2>Activity over time</h2>
              <p>Trace volume returned by the backend.</p>
            </div>
            <div className="legend">
              <span>
                <i className="legend-blue" />
                Traces
              </span>
            </div>
          </div>
          <ActivityChart data={data?.activity ?? []} />
        </section>
        <section className="analytics-card">
          <div className="card-heading">
            <div>
              <h2>Cost by model</h2>
              <p>Recorded LLM spend by model.</p>
            </div>
            <button type="button" className="card-link" onClick={onLogs}>
              View logs <ArrowUpRight size={13} />
            </button>
          </div>
          <CostChart data={data?.cost_by_model ?? []} />
        </section>
        <section className="analytics-card">
          <div className="card-heading">
            <div>
              <h2>Reliability</h2>
              <p>Current trace outcomes.</p>
            </div>
          </div>
          <Reliability data={data?.reliability ?? { success: 0, error: 0, running: 0 }} />
        </section>
        <section className="analytics-card agent-card">
          <div className="card-heading">
            <div>
              <h2>Agent performance</h2>
              <p>Trace participation from recorded spans.</p>
            </div>
          </div>
          <div className="agent-table">
            <div className="agent-table-head">
              <span>AGENT</span>
              <span>TRACES</span>
              <span>ERROR RATE</span>
              <span>P95</span>
            </div>
            {data?.agents.length ? (
              data.agents.map((agent, index) => (
                <button type="button" className="agent-row" key={agent.name} onClick={onLogs}>
                  <span>
                    <i className={`agent-dot ${["blue", "purple", "green", "orange"][index % 4]}`} />
                    {agent.name}
                  </span>
                  <strong>{formatNumber(agent.traces)}</strong>
                  <span className={agent.error_rate > 5 ? "error-text" : "muted-text"}>{agent.error_rate.toFixed(1)}%</span>
                  <span>{formatDuration(agent.p95_duration_ms)}</span>
                  <ArrowUpRight size={13} />
                </button>
              ))
            ) : (
              <div className="chart-empty">No named agents recorded</div>
            )}
          </div>
        </section>
      </div>

      {data && (
        <div className="dashboard-footer">
          <span>
            <Database size={13} /> Updated {new Date(data.generated_at).toLocaleString()}
          </span>
          <span>
            <ShieldCheck size={13} /> Metrics use redacted project data
          </span>
        </div>
      )}
    </>
  );
}
