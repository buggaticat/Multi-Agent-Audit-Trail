const DEFAULT_BACKEND_URL = "http://localhost:8000";

export function backendUrl(path: string): string {
  const base =
    process.env.AUDITAGENT_API_URL ??
    process.env.BACKEND_URL ??
    process.env.NEXT_PUBLIC_AUDITAGENT_API_URL ??
    DEFAULT_BACKEND_URL;
  return `${base.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
}

export function projectId(): string {
  return (
    process.env.AUDIT_TRAIL_PROJECT_ID ??
    process.env.NEXT_PUBLIC_AUDIT_TRAIL_PROJECT_ID ??
    process.env.AUDITAGENT_PROJECT_ID ??
    process.env.NEXT_PUBLIC_AUDITAGENT_PROJECT_ID ??
    "default"
  );
}

export async function backendFetch(path: string, init?: RequestInit): Promise<Response> {
  const timeoutSignal = AbortSignal.timeout(30_000);
  const signal = init?.signal ? AbortSignal.any([init.signal, timeoutSignal]) : timeoutSignal;
  return fetch(backendUrl(path), {
    ...init,
    cache: "no-store",
    signal,
  });
}

export async function forward(response: Response): Promise<Response> {
  const body = await response.text();
  return new Response(body, {
    status: response.status,
    headers: { "content-type": response.headers.get("content-type") ?? "application/json" },
  });
}

export function unavailable(error: unknown): Response {
  const detail = error instanceof Error ? error.message : "Unknown backend error";
  return Response.json({ detail: `Backend unavailable: ${detail}` }, { status: 502 });
}
