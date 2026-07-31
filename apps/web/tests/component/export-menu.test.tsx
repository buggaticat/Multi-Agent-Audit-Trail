import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ExportMenu } from "@/app/components/export-menu";
import { exportRows } from "@/app/lib/audit-agent";

vi.mock("@/app/lib/audit-agent", async () => {
  const actual = await vi.importActual<typeof import("@/app/lib/audit-agent")>("@/app/lib/audit-agent");
  return {
    ...actual,
    exportRows: vi.fn(),
  };
});

afterEach(() => {
  vi.clearAllMocks();
});

test("opens the export menu and delegates the selected format", async () => {
  const rows = [{ id: "row-1", name: "Example" }];

  render(React.createElement(ExportMenu, { rows, baseName: "auditagent-logs" }));

  fireEvent.click(screen.getByRole("button", { name: /download/i }));
  fireEvent.click(screen.getByRole("button", { name: "JSON" }));

  await waitFor(() => {
    expect(exportRows).toHaveBeenCalledWith(rows, "json", "auditagent-logs");
  });
});
