import { backendFetch, forward, projectId, unavailable } from "@/lib/backend";

export async function GET(request: Request): Promise<Response> {
  const params = new URL(request.url).searchParams;
  params.set("project_id", projectId());
  try {
    return forward(await backendFetch(`/api/dashboard?${params.toString()}`));
  } catch (error) {
    return unavailable(error);
  }
}
