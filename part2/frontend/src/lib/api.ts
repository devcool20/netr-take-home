import type {
  AskHistoryMessage,
  AskResponse,
  CityFilter,
  DashboardResponse,
  DrilldownResponse,
  KeywordsResponse,
  MorningSummary,
  StoresResponse,
  TrendsResponse,
  TrustReport,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

function cityParam(city: CityFilter): string {
  return city === "All Cities" ? "" : `city=${encodeURIComponent(city)}`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const isGet = !init?.method || init.method.toUpperCase() === "GET";
  const maxAttempts = isGet ? 2 : 1;
  let lastErr: unknown;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        ...init,
        cache: "no-store",
      });
      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const body = (await res.json()) as { detail?: string };
          if (body.detail) detail = body.detail;
        } catch {
          // ignore non-json error bodies
        }
        const err = new Error(detail) as Error & { status?: number };
        err.status = res.status;
        if (isGet && attempt < maxAttempts && (res.status === 502 || res.status === 503 || res.status === 504)) {
          await new Promise((r) => setTimeout(r, 1500));
          continue;
        }
        throw err;
      }
      return (await res.json()) as T;
    } catch (err) {
      lastErr = err;
      const status = (err as { status?: number })?.status;
      if (isGet && attempt < maxAttempts && status === undefined) {
        await new Promise((r) => setTimeout(r, 1500));
        continue;
      }
      throw err;
    }
  }
  throw lastErr;
}

export async function fetchDashboard(city: CityFilter): Promise<DashboardResponse> {
  const q = cityParam(city);
  try {
    return await fetchJson<DashboardResponse>(`/api/dashboard${q ? `?${q}` : ""}`);
  } catch (err) {
    const status = (err as { status?: number })?.status;
    if (status !== 404) throw err;
    const [trust, summary, trends, keywords, stores] = await Promise.all([
      fetchTrustReport(),
      fetchMorningSummary(city),
      fetchTrends(city),
      fetchKeywords(city),
      fetchStores(),
    ]);
    return { trust, summary, trends, keywords, stores };
  }
}

export function fetchTrustReport(): Promise<TrustReport> {
  return fetchJson<TrustReport>("/api/trust");
}

export function fetchMorningSummary(city: CityFilter): Promise<MorningSummary> {
  const q = cityParam(city);
  return fetchJson<MorningSummary>(`/api/morning-summary${q ? `?${q}` : ""}`);
}

export function fetchTrends(city: CityFilter): Promise<TrendsResponse> {
  const q = cityParam(city);
  return fetchJson<TrendsResponse>(`/api/trends${q ? `?${q}` : ""}`);
}

export function fetchKeywords(city: CityFilter): Promise<KeywordsResponse> {
  const q = cityParam(city);
  return fetchJson<KeywordsResponse>(`/api/keywords${q ? `?${q}` : ""}`);
}

export function fetchStores(): Promise<StoresResponse> {
  return fetchJson<StoresResponse>("/api/stores");
}

export function fetchDrilldown(params: {
  keyword?: string;
  store_id?: string;
  city?: string;
  day?: string;
  include_alias?: boolean;
}): Promise<DrilldownResponse> {
  const qs = new URLSearchParams();
  if (params.keyword) qs.set("keyword", params.keyword);
  if (params.store_id) qs.set("store_id", params.store_id);
  if (params.city && params.city !== "All Cities") qs.set("city", params.city);
  if (params.day) qs.set("day", params.day);
  if (params.include_alias) qs.set("include_alias", "true");
  const str = qs.toString();
  return fetchJson<DrilldownResponse>(`/api/drilldown${str ? `?${str}` : ""}`);
}

export function postAskQuestion(
  question: string,
  history: AskHistoryMessage[] = []
): Promise<AskResponse> {
  return fetchJson<AskResponse>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });
}
