export type CityFilter = "All Cities" | "Bengaluru" | "Pune";

export interface DuplicateAlias {
  canonical_store_id: string;
  canonical_name: string;
  alias_store_id: string;
  alias_name: string;
  city: string;
  identical_coords: boolean;
  matching_serp_rows: number;
  signature_sha256?: string;
  action: string;
}

export interface PartialStoreDetail {
  store_id: string;
  store_name: string;
  slice_count: number;
}

export interface PartialFailureDetail {
  day: string;
  error: string;
  slice_count: number;
  stores: string[];
  store_details?: PartialStoreDetail[];
  keywords_count: number;
  keywords: string[];
  top8_page1_valid: boolean;
  pages_2_3_valid: boolean;
  note: string;
}

export interface LegitimateEmptyDetail {
  keyword: string;
  city: string;
  stores: string[];
  slice_count: number;
  note: string;
}

export interface TrustReport {
  trust_status: "healthy" | "trusted_with_caveats" | "degraded";
  summary_headline: string;
  dimensions: {
    raw_stores_count: number;
    active_dedup_stores_count: number;
    keywords_count: number;
    days_count: number;
    day_range: [string, string] | string[];
  };
  coverage: {
    raw_slices_total: number;
    dedup_slices_total: number;
    complete_non_empty_slices: number;
    legitimate_empty_slices: number;
    partial_page1_valid_slices: number;
    top8_unmeasured_slices: number;
    failed_slices: number;
    store_mismatch_slices: number;
    top8_coverage_pct: number;
    full_serp_coverage_pct: number;
  };
  duplicate_aliases: DuplicateAlias[];
  excluded_store_ids: string[];
  partial_page2_3_failures: PartialFailureDetail[];
  store_mismatches: Array<Record<string, unknown>>;
  unmeasured_top8_slices: Array<Record<string, unknown>>;
  legitimate_empty_slices: LegitimateEmptyDetail[];
  issues_found: string[];
}

export interface BrandKpis {
  measured_slices: number;
  organic_sov_pct: number;
  sponsored_sov_pct: number;
  total_sov_pct: number;
  top8_dcg: number;
  avg_top8_rank: number | null;
  in_stock_pct: number | null;
  brand_top8_slots: number;
  organic_slots: number;
  sponsored_slots: number;
  oos_slots: number;
}

export interface OosAlert {
  store_id: string;
  store_name: string;
  city: string;
  product_id: string;
  title: string;
  keyword: string;
  monthly_searches: number;
  oos_days: number;
  total_days: number;
  top8_oos_days: number;
  first_oos_day: string;
  latest_oos_day: string;
  active_on_latest_day: boolean;
  best_position: number;
  severity: "critical" | "high";
}

export interface CompetitorAttribution {
  competitor: string;
  city: string;
  keyword: string;
  monthly_searches: number;
  stores: string[];
  started_from_day: string;
  peakfuel_total_sov_delta_pp: number;
  peakfuel_organic_sov_delta_pp: number;
  competitor_total_sov_delta_pp: number;
  competitor_organic_sov_delta_pp: number;
  competitor_sponsored_sov_delta_pp: number;
  stock_first_note: string;
  attributed_cause: string;
}

export interface MorningSummary {
  brand: string;
  city: string | null;
  active_stores_count: number;
  latest_day: string;
  previous_day: string;
  baseline_window: [string, string];
  executive_headline: string;
  kpis: {
    latest: BrandKpis;
    previous_day: BrandKpis;
    baseline_week1: BrandKpis;
    deltas_vs_prev_day: {
      organic_sov_pp: number;
      sponsored_sov_pp: number;
      top8_dcg: number;
    };
    deltas_vs_baseline: {
      organic_sov_pp: number;
      sponsored_sov_pp: number;
      top8_dcg: number;
    };
  };
  stock_first: {
    overall_in_stock_pct: number | null;
    top8_in_stock_pct: number | null;
    total_oos_appearances: number;
    chronic_oos_alerts_count: number;
    alerts: OosAlert[];
  };
  competitor_attribution: CompetitorAttribution[];
  trust: {
    trust_status: string;
    summary_headline: string;
    top8_coverage_pct: number;
    full_serp_coverage_pct: number;
    excluded_store_ids: string[];
    partial_page2_3_slices: number;
  };
}

export interface DailyTrendPoint extends BrandKpis {
  day: string;
  partial_pages_2_3_slices: number;
}

export interface TrendsResponse {
  city: string | null;
  day_range: string[];
  excluded_store_ids: string[];
  daily: DailyTrendPoint[];
}

export interface KeywordItem {
  keyword: string;
  monthly_searches: number;
  overall: BrandKpis;
  recent: BrandKpis;
  baseline: BrandKpis;
  organic_sov_delta_pp: number;
  sponsored_sov_delta_pp: number;
  dcg_delta: number;
  top_competitor: string | null;
}

export interface KeywordsResponse {
  city: string | null;
  excluded_store_ids: string[];
  keywords: KeywordItem[];
}

export interface StoreItem {
  store_id: string;
  name: string;
  city: string;
  lat: number;
  lng: number;
  is_duplicate_alias: boolean;
  excluded_from_aggregations: boolean;
  partial_pages_2_3_slices: number;
  overall: BrandKpis;
  recent: BrandKpis;
  organic_sov_delta_pp: number;
  dcg_delta: number;
}

export interface StoresResponse {
  excluded_store_ids: string[];
  duplicate_aliases: DuplicateAlias[];
  cities: Array<{
    city: string;
    active_stores_count: number;
    overall: BrandKpis;
    recent: BrandKpis;
    baseline: BrandKpis;
    organic_sov_delta_pp: number;
    sponsored_sov_delta_pp: number;
    dcg_delta: number;
  }>;
  stores: StoreItem[];
}

export interface DrilldownSlice {
  store_id: string;
  store_name: string;
  city: string;
  keyword: string;
  day: string;
  status: string;
  expected_total: number | null;
  pages_fetched: number;
  max_page_expected: number | null;
  last_error: string | null;
  p1_status: string | null;
  is_duplicate_alias: boolean;
  top8_valid: boolean;
  full_serp_valid: boolean;
}

export interface SerpItem {
  store_id: string;
  store_name: string;
  city: string;
  keyword: string;
  day: string;
  page: number;
  position: number;
  product_id: string;
  title: string;
  brand: string;
  price: number;
  mrp: number;
  in_stock: boolean;
  sponsored: boolean;
}

export interface DrilldownResponse {
  filters: {
    keyword: string | null;
    store_id: string | null;
    city: string | null;
    day: string | null;
    include_alias: boolean;
  };
  excluded_store_ids: string[];
  slices: DrilldownSlice[];
  results: SerpItem[];
}

export interface AskEvidenceItem {
  tool: string;
  args: Record<string, unknown>;
  summary: string;
  duration_ms: number;
  output_preview: string;
}

export interface AskResponse {
  question: string;
  answer: string;
  evidence: AskEvidenceItem[];
  grounding_check: {
    tools_executed: number;
    cited_numbers_checked: number;
    matched_numbers: string[];
    unmatched_numbers: string[];
  };
  trust_warnings: string[];
  model: string;
}

export interface AskHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface DashboardResponse {
  trust: TrustReport;
  summary: MorningSummary;
  trends: TrendsResponse;
  keywords: KeywordsResponse;
  stores: StoresResponse;
}
