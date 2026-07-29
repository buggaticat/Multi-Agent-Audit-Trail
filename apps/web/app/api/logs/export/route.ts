export const runtime = "nodejs";

import { backendFetch, forward, projectId, unavailable } from "@/lib/backend";

function buildQuery(request: Request): string {
  const url = new URL(request.url);
  const params = new URLSearchParams(url.searchParams);
  params.set("project_id", projectId());
  return params.toString();
}

export async function GET(request: Request): Promise<Response> {
  try {
    return forward(await backendFetch(`/api/logs/export?${buildQuery(request)}`));
  } catch (error) {
    return unavailable(error);
  }
}

export async function POST(request: Request): Promise<Response> {
  try {
    return forward(
      await backendFetch("/api/logs/export", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: await request.text(),
      }),
    );
  } catch (error) {
    return unavailable(error);
  }
}
