export type ApiHealthStatus =
  | { reachable: true; status: string }
  | { reachable: false; error: string };

/**
 * Server-side probe of the API `GET /api/v1/health/live` endpoint.
 * Used only by the Stage 1 foundation home page to show a truthful
 * "API reachable / unreachable" state — never a hard-coded success.
 */
export async function getApiHealth(baseUrl: string): Promise<ApiHealthStatus> {
  try {
    const response = await fetch(`${baseUrl}/api/v1/health/live`, {
      cache: "no-store",
    });
    if (!response.ok) {
      return { reachable: false, error: `API responded with HTTP ${response.status}` };
    }
    const body = (await response.json()) as { status?: string };
    return { reachable: true, status: body.status ?? "unknown" };
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return { reachable: false, error: message };
  }
}
