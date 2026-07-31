import assert from "node:assert/strict";
import test from "node:test";

import {
  apiError,
  compareSpansOldestFirst,
  formatCell,
  formatCost,
  formatDelta,
  formatDuration,
  formatUtcTimestamp,
  orderSpansForWaterfall,
} from "@/app/lib/audit-agent";

test("format helpers return stable, human-friendly values", () => {
  assert.equal(formatCost(null), "-");
  assert.equal(formatCost(1.234567), "$1.23457");
  assert.equal(formatDuration(null), "-");
  assert.equal(formatDuration(44), "44ms");
  assert.equal(formatDuration(1_234), "1.23s");
  assert.equal(formatDelta(null), "No prior data");
  assert.equal(formatDelta(12.34), "+12.3%");
  assert.equal(formatDelta(-7.89), "-7.9%");
  assert.equal(formatCell(null), "-");
  assert.equal(formatCell(true), "true");
  assert.equal(formatCell(1234), "1,234");
  assert.equal(formatCell({ answer: 42 }), JSON.stringify({ answer: 42 }));
});

test("apiError and timestamp parsing follow the public contract", () => {
  assert.equal(apiError({ detail: "Bad request" }, "fallback"), "Bad request");
  assert.equal(apiError({}, "fallback"), "fallback");
  assert.deepEqual(formatUtcTimestamp("2026-07-29T12:34:56Z"), {
    date: "2026-07-29",
    time: "12:34:56",
  });
  assert.equal(formatUtcTimestamp("not-a-date"), null);
});

test("orderSpansForWaterfall keeps parents before children and preserves malformed rows", () => {
  const spans = [
    { id: "child", parent_span_id: "root", started_at: "2026-07-29T00:01:00Z" },
    { id: "orphan", parent_span_id: "missing", started_at: "2026-07-29T00:02:00Z" },
    { id: "root", parent_span_id: null, started_at: "2026-07-29T00:00:00Z" },
    { id: "cycle-a", parent_span_id: "cycle-b", started_at: null },
    { id: "cycle-b", parent_span_id: "cycle-a", started_at: null },
  ] as Array<any>;

  const ordered = orderSpansForWaterfall(spans);
  assert.deepEqual(ordered.map((span) => span.id), ["root", "child", "orphan", "cycle-a", "cycle-b"]);
  assert.ok(compareSpansOldestFirst({ id: "a", started_at: null } as any, { id: "b", started_at: null } as any) < 0);
});
