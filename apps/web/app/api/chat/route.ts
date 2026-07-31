export const runtime = "nodejs";

import fs from "node:fs";
import path from "node:path";

import { backendFetch, forward, projectId, unavailable } from "@/lib/backend";

function readEnvFile(filePath: string): Record<string, string> {
  if (!fs.existsSync(filePath)) return {};
  const vars: Record<string, string> = {};
  for (const rawLine of fs.readFileSync(filePath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const [key, ...rest] = line.split("=");
    const value = rest.join("=").trim().replace(/^['"]|['"]$/g, "");
    if (key.trim() && value) vars[key.trim()] = value;
  }
  return vars;
}

function env(name: string): string {
  const direct = process.env[name]?.trim();
  if (direct) return direct;
  const candidates = [
    path.resolve(process.cwd(), ".env.local"),
    path.resolve(process.cwd(), ".env"),
    path.resolve(process.cwd(), "..", ".env.local"),
    path.resolve(process.cwd(), "..", ".env"),
  ];
  for (const candidate of candidates) {
    const value = readEnvFile(candidate)[name]?.trim();
    if (value) return value;
  }
  return "";
}

function chatbotApiKey(): string {
  const direct =
    process.env.CHATBOT_API_KEY?.trim() ||
    process.env.AUDITAGENT_CHATBOT_API_KEY?.trim() ||
    process.env.BACKEND_CHATBOT_API_KEY?.trim() ||
    "";
  if (direct) return direct;

  return (
    env("CHATBOT_API_KEY") ||
    env("AUDITAGENT_CHATBOT_API_KEY") ||
    env("BACKEND_CHATBOT_API_KEY") ||
    ""
  ).trim();
}

export async function POST(request: Request): Promise<Response> {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json({ detail: "Invalid JSON request." }, { status: 400 });
  }
  if (!body || typeof body !== "object") {
    return Response.json({ detail: "A chat request body is required." }, { status: 400 });
  }
  const payload = { ...(body as Record<string, unknown>), project_id: projectId() };
  const headers: Record<string, string> = { "content-type": "application/json" };
  const apiKey = chatbotApiKey();
  if (!apiKey) {
    return Response.json(
      {
        detail:
          "Chatbot authentication is not configured on the Next.js server. Set CHATBOT_API_KEY (or AUDITAGENT_CHATBOT_API_KEY) and restart the web process.",
      },
      { status: 503 },
    );
  }
  headers.authorization = `Bearer ${apiKey}`;
  try {
    return forward(
      await backendFetch("/api/chat/query", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
        signal: request.signal,
      }),
    );
  } catch (error) {
    return unavailable(error);
  }
}

export async function GET(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const threadId = url.searchParams.get("thread_id")?.trim();
  if (!threadId) {
    return Response.json({ detail: "A thread_id query parameter is required." }, { status: 400 });
  }
  const params = new URLSearchParams(url.searchParams);
  params.set("project_id", projectId());
  const headers: Record<string, string> = {};
  const apiKey = chatbotApiKey();
  if (!apiKey) {
    return Response.json(
      {
        detail:
          "Chatbot authentication is not configured on the Next.js server. Set CHATBOT_API_KEY (or AUDITAGENT_CHATBOT_API_KEY) and restart the web process.",
      },
      { status: 503 },
    );
  }
  headers.authorization = `Bearer ${apiKey}`;
  try {
    return forward(
      await backendFetch(`/api/chat/history?${params.toString()}`, {
        method: "GET",
        headers,
        signal: request.signal,
      }),
    );
  } catch (error) {
    return unavailable(error);
  }
}
