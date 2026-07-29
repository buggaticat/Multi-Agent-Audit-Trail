import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "AuditAgent - Trace intelligence",
  description: "Investigate AI agent traces and operational quality.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
