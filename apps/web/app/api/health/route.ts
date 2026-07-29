import { backendFetch, forward, unavailable } from "@/lib/backend";

export async function GET(): Promise<Response> {
  try {
    return forward(await backendFetch("/health"));
  } catch (error) {
    return unavailable(error);
  }
}
