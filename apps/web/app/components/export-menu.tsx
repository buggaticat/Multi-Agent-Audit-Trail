"use client";

import { ChevronDown, Download } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { exportRows, type ExportFormat } from "@/app/lib/audit-agent";

const FORMAT_LABELS: Record<ExportFormat, string> = {
  json: "JSON",
  csv: "CSV",
  sqlite: "SQLite",
};

export function ExportMenu({
  rows,
  baseName,
  label = "Download",
  compact = false,
  formats = ["json", "csv", "sqlite"],
}: {
  rows: Record<string, unknown>[];
  baseName: string;
  label?: string;
  compact?: boolean;
  formats?: ExportFormat[];
}) {
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;

    const closeMenu = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);
    };

    document.addEventListener("mousedown", closeMenu);
    return () => document.removeEventListener("mousedown", closeMenu);
  }, [open]);

  const runExport = async (format: ExportFormat) => {
    setOpen(false);

    try {
      await exportRows(rows, format, baseName);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      window.alert(error instanceof Error ? error.message : "Could not export the logs.");
    }
  };

  const exportFormats = formats ?? (["json", "csv", "sqlite"] as ExportFormat[]);

  return (
    <div className={`export-menu${compact ? " compact" : ""}`} ref={menuRef}>
      <button
        type="button"
        className={compact ? "export-menu-trigger" : "secondary-button export-menu-trigger"}
        onClick={() => setOpen((value) => !value)}
        disabled={!rows.length}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <Download size={compact ? 13 : 14} /> {label} <ChevronDown size={compact ? 11 : 13} />
      </button>

      {open && (
        <div className="export-menu-popover" role="menu">
          {exportFormats.map((format) => (
            <button key={format} type="button" onClick={() => void runExport(format)}>
              {FORMAT_LABELS[format]}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
