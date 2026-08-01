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
  exportRows,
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

test("exportRows falls back to a browser download when the save picker is unavailable", async () => {
  const rows = [{ id: "row-1", name: "Example" }];
  const clicked: Array<{ href: string; download: string }> = [];
  const appended: unknown[] = [];
  const revoked: string[] = [];
  const originalWindow = (globalThis as typeof globalThis & { window?: unknown }).window;
  const originalDocument = globalThis.document;
  const originalCreateObjectURL = (URL as typeof URL & { createObjectURL?: (blob: Blob) => string }).createObjectURL;
  const originalRevokeObjectURL = (URL as typeof URL & { revokeObjectURL?: (url: string) => void }).revokeObjectURL;

  const anchor = {
    href: "",
    download: "",
    style: {},
    click() {
      clicked.push({ href: this.href, download: this.download });
    },
    remove() {},
  };

  const globalWindow = globalThis as unknown as { window?: Window };
  globalWindow.window = {} as unknown as Window;
  (globalThis as typeof globalThis & { document: unknown }).document = {
    body: {
      appendChild(node: unknown) {
        appended.push(node);
      },
    },
    createElement(tag: string) {
      assert.equal(tag, "a");
      return anchor;
    },
  } as Document;
  (URL as typeof URL & { createObjectURL: (blob: Blob) => string }).createObjectURL = () => "blob:export-1";
  (URL as typeof URL & { revokeObjectURL: (url: string) => void }).revokeObjectURL = (url: string) => {
    revoked.push(url);
  };

  try {
    await exportRows(rows, "json", "auditagent-logs");
    await new Promise((resolve) => setTimeout(resolve, 0));
  } finally {
    globalWindow.window = originalWindow as Window | undefined;
    globalThis.document = originalDocument;
    if (originalCreateObjectURL) {
      (URL as typeof URL & { createObjectURL?: (blob: Blob) => string }).createObjectURL = originalCreateObjectURL;
    } else {
      Reflect.deleteProperty(URL as typeof URL & { createObjectURL?: (blob: Blob) => string }, "createObjectURL");
    }
    if (originalRevokeObjectURL) {
      (URL as typeof URL & { revokeObjectURL?: (url: string) => void }).revokeObjectURL = originalRevokeObjectURL;
    } else {
      Reflect.deleteProperty(URL as typeof URL & { revokeObjectURL?: (url: string) => void }, "revokeObjectURL");
    }
  }

  assert.equal(appended.length, 1);
  assert.equal(clicked.length, 1);
  assert.equal(clicked[0].download, "auditagent-logs.json");
  assert.equal(revoked[0], "blob:export-1");
});
