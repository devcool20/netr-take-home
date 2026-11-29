"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  PackageX,
  Share2,
  Store,
  TrendingUp,
  Zap,
} from "lucide-react";
import {
  fetchDashboard,
  postAskQuestion,
} from "@/lib/api";
import type {
  AskHistoryMessage,
  CityFilter,
  DashboardResponse,
  KeywordsResponse,
  MorningSummary,
  StoresResponse,
  TrendsResponse,
  TrustReport,
} from "@/lib/types";
import { AskDrawer, type AskThreadItem } from "@/components/AskDrawer";
import { DrilldownModal } from "@/components/DrilldownModal";
import { FloatingAskBar } from "@/components/FloatingAskBar";
import { BounceSymbol, PulseStatusDot } from "@/components/SymbolEffects";
import { TopBar, formatHumanDate } from "@/components/TopBar";
import { TrustModal } from "@/components/TrustModal";
import { VisibilityTrendCard } from "@/components/VisibilityTrendCard";

function formatDelta(val: number, suffix = " pp", decimals = 2): string {
  const sign = val > 0 ? "+" : "";
  return `${sign}${val.toFixed(decimals)}${suffix}`;
}

export default function MorningCommandCenterPage() {
  const [city, setCity] = useState<CityFilter>("All Cities");
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);

  const [trust, setTrust] = useState<TrustReport | null>(null);
  const [summary, setSummary] = useState<MorningSummary | null>(null);
  const [trends, setTrends] = useState<TrendsResponse | null>(null);
  const [keywordsResp, setKeywordsResp] = useState<KeywordsResponse | null>(null);
  const [storesResp, setStoresResp] = useState<StoresResponse | null>(null);

  const [trustOpen, setTrustOpen] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [askThread, setAskThread] = useState<AskThreadItem[]>([]);
  const [exportBounce, setExportBounce] = useState(0);

  const [drilldown, setDrilldown] = useState<{
    open: boolean;
    keyword: string;
    storeId: string;
    day: string;
  }>({
    open: false,
    keyword: "protein bar",
    storeId: "S04",
    day: "2026-11-14",
  });

  const reqSeqRef = useRef(0);
  const cityCacheRef = useRef<Partial<Record<CityFilter, DashboardResponse>>>({});
  const [slowWake, setSlowWake] = useState(false);

  const applyDashboard = useCallback((data: DashboardResponse) => {
    setTrust(data.trust);
    setSummary(data.summary);
    setTrends(data.trends);
    setKeywordsResp(data.keywords);
    setStoresResp(data.stores);
  }, []);

  const loadCityData = useCallback(
    async (selectedCity: CityFilter, forceRefresh = false) => {
      const cached = !forceRefresh ? cityCacheRef.current[selectedCity] : undefined;
      if (cached) {
        reqSeqRef.current++;
        applyDashboard(cached);
        setLoading(false);
        setSlowWake(false);
        setApiError(null);
        return;
      }

      const seq = ++reqSeqRef.current;
      setLoading(true);
      setSlowWake(false);
      setApiError(null);
      const wakeTimer = setTimeout(() => {
        if (seq === reqSeqRef.current) setSlowWake(true);
      }, 2500);

      try {
        const data = await fetchDashboard(selectedCity);
        if (seq !== reqSeqRef.current) return;
        cityCacheRef.current[selectedCity] = data;
        applyDashboard(data);
      } catch (err) {
        if (seq !== reqSeqRef.current) return;
        setApiError(err instanceof Error ? err.message : "Failed to connect to FastAPI backend");
      } finally {
        clearTimeout(wakeTimer);
        if (seq === reqSeqRef.current) {
          setLoading(false);
          setSlowWake(false);
        }
      }
    },
    [applyDashboard]
  );

  useEffect(() => {
    loadCityData(city);
  }, [city, loadCityData]);

  const handleAsk = async (question: string) => {
    const history: AskHistoryMessage[] = askThread.flatMap((item) =>
      item.response
        ? [
            { role: "user" as const, content: item.question },
            { role: "assistant" as const, content: item.response.answer },
          ]
        : []
    );
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setAskOpen(true);
    setAskThread((prev) => [...prev, { id, question, loading: true }]);
    try {
      const res = await postAskQuestion(question, history);
      setAskThread((prev) =>
        prev.map((item) => (item.id === id ? { ...item, loading: false, response: res } : item))
      );
    } catch (err) {
      const e = err as Error & { status?: number };
      setAskThread((prev) =>
        prev.map((item) =>
          item.id === id
            ? {
                ...item,
                loading: false,
                error: e.message || "Request failed",
                errorStatus: e.status,
              }
            : item
        )
      );
    }
  };

  const openDrilldown = (keyword: string, storeId?: string, day?: string) => {
    const fallbackStore =
      storeId ??
      storesResp?.stores.find(
        (s) => !s.is_duplicate_alias && (city === "All Cities" || s.city === city)
      )?.store_id ??
      "S04";
    setDrilldown({
      open: true,
      keyword,
      storeId: fallbackStore,
      day: day ?? summary?.latest_day ?? "2026-11-14",
    });
  };

  const handleExportBrief = () => {
    if (!summary) return;
    setExportBounce((n) => n + 1);
    const payload = {
      exported_at: new Date().toISOString(),
      city_scope: city,
      summary,
      trust,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `peakfuel-morning-brief-${summary.latest_day}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const totalSearchVolume = useMemo(
    () => (keywordsResp?.keywords ?? []).reduce((acc, k) => acc + k.monthly_searches, 0),
    [keywordsResp]
  );

  const visibleStores = useMemo(() => {
    const all = storesResp?.stores ?? [];
    const scoped = city === "All Cities" ? all : all.filter((s) => s.city === city);
    const active = scoped
      .filter((s) => !s.is_duplicate_alias)
      .sort((a, b) => (a.overall.in_stock_pct ?? 100) - (b.overall.in_stock_pct ?? 100));
    const aliases = scoped.filter((s) => s.is_duplicate_alias);
    return [...active.slice(0, aliases.length ? 2 : 3), ...aliases];
  }, [storesResp, city]);

  const latest = summary?.kpis.latest;
  const base = summary?.kpis.baseline_week1;
  const deltas = summary?.kpis.deltas_vs_baseline;
  const topOos = summary?.stock_first.alerts[0];
  const oosStoresText = useMemo(() => {
    if (!topOos || !summary) return "";
    const matching = summary.stock_first.alerts.filter(
      (a) => a.product_id === topOos.product_id && a.keyword === topOos.keyword
    );
    return matching.map((m) => `${m.store_id} ${m.store_name}`).join(" & ");
  }, [summary, topOos]);

  const topComp = summary?.competitor_attribution[0];
  const allDays = useMemo(() => (trends?.daily ?? []).map((d) => d.day), [trends]);
  const allKeywords = useMemo(
    () => (keywordsResp?.keywords ?? []).map((k) => k.keyword),
    [keywordsResp]
  );

  return (
    <div className="min-h-screen bg-netr-grid text-text-primary">
      <TopBar
        city={city}
        onCityChange={setCity}
        trust={trust}
        isLoading={loading}
        onOpenTrust={() => setTrustOpen(true)}
      />

      <main className="w-full pt-32 md:pt-24 pb-44 sm:pb-40">
        <div className="max-w-[1400px] mx-auto px-3 sm:px-6 space-y-4 sm:space-y-6">
          {apiError && (
            <div className="rounded-bento bg-system-red/10 border border-system-red/25 p-4 sm:p-5 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 text-[13px] text-system-red font-medium">
                <AlertTriangle className="w-5 h-5 shrink-0" />
                <span>
                  Backend unreachable ({apiError}). Please wait a moment and retry.
                </span>
              </div>
              <button
                type="button"
                onClick={() => loadCityData(city, true)}
                className="px-4 py-1.5 rounded-full bg-white text-text-primary text-[12px] font-semibold shadow-sm"
              >
                Retry
              </button>
            </div>
          )}

          {/* 1. 30-SECOND HERO BRIEF */}
          <section className="rounded-bento bg-surface-card border border-black/[0.06] shadow-bento hover:shadow-bento-hover transition-shadow p-4 sm:p-7 relative overflow-hidden">
            <div className="relative z-10 flex flex-col md:flex-row md:items-start justify-between gap-4 sm:gap-6">
              <div className="space-y-3 sm:space-y-3.5 max-w-4xl min-w-0">
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium text-text-secondary tnum">
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-system-blue/10 text-system-blue font-semibold">
                    <Zap className="w-3 h-3" />
                    30-SECOND BRIEF
                  </span>
                  <span className="text-text-tertiary">·</span>
                  <span>
                    {summary
                      ? `${formatHumanDate(summary.latest_day)} · ${summary.city ?? "All Cities"}${
                          loading && (summary.city ?? "All Cities") !== city
                            ? ` (updating to ${city}...)`
                            : ""
                        }`
                      : slowWake
                        ? "Waking up analytics backend (cold start may take ~30s)..."
                        : "Loading morning brief..."}
                  </span>
                </div>

                <div
                  key={`${summary?.city ?? "all"}-${summary?.latest_day ?? "load"}`}
                  className="pf-brief-swap space-y-3"
                >
                  {summary && latest && deltas ? (
                    <>
                      <h1
                        className={`text-[22px] sm:text-[26px] font-semibold tracking-[-0.025em] text-text-primary leading-snug transition-opacity duration-200 tnum ${
                          loading ? "opacity-60" : "opacity-100"
                        }`}
                      >
                        Organic Top-8 SOV{" "}
                        {deltas.organic_sov_pp < 0 ? "slipped " : "gained "}
                        <span
                          className={
                            deltas.organic_sov_pp < 0
                              ? "text-system-red font-bold"
                              : "text-secondary font-bold"
                          }
                        >
                          {formatDelta(deltas.organic_sov_pp)}
                        </span>{" "}
                        to {latest.organic_sov_pct.toFixed(2)}%
                        {topOos
                          ? ` — fix ${topOos.store_name} stockouts${
                              topComp ? ` before matching ${topComp.competitor}'s push` : ""
                            }.`
                          : "."}
                      </h1>
                      <p
                        className={`text-[14px] text-text-secondary leading-relaxed transition-opacity duration-200 tnum ${
                          loading ? "opacity-60" : "opacity-100"
                        }`}
                      >
                        Sponsored Top-8 SOV is{" "}
                        <strong className="text-text-primary font-semibold">
                          {latest.sponsored_sov_pct.toFixed(2)}%
                        </strong>{" "}
                        ({formatDelta(deltas.sponsored_sov_pp)} vs W1).{" "}
                        {topOos && (
                          <>
                            <strong className="text-text-primary font-semibold">
                              {topOos.title}
                            </strong>{" "}
                            is OOS in {topOos.store_name} ({topOos.city}) for {topOos.oos_days} days
                            on &lsquo;{topOos.keyword}&rsquo;.{" "}
                          </>
                        )}
                        {topComp && (
                          <>
                            <strong className="text-text-primary font-semibold">
                              {topComp.competitor}
                            </strong>{" "}
                            gained {formatDelta(topComp.competitor_total_sov_delta_pp)} in{" "}
                            {topComp.city} on &lsquo;{topComp.keyword}&rsquo; since{" "}
                            {formatHumanDate(topComp.started_from_day, false)}.
                          </>
                        )}
                      </p>
                    </>
                  ) : (
                    <h1 className="text-[22px] sm:text-[26px] font-semibold tracking-[-0.025em] text-text-primary leading-snug">
                      Loading live Peakfuel shelf visibility &amp; stock-first diagnosis...
                    </h1>
                  )}

                  {/* Calm Neutral Metadata Pills with Semantic Status Dots */}
                  {summary && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5 tnum">
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-black/[0.035] border border-black/[0.05] text-text-primary text-[12px] font-medium">
                        <PulseStatusDot active={true} colorClass="bg-system-red" />
                        {summary.stock_first.chronic_oos_alerts_count} Chronic OOS Alerts
                      </span>
                      {topComp && (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-black/[0.035] border border-black/[0.05] text-text-primary text-[12px] font-medium">
                          <span className="w-2 h-2 rounded-full bg-system-orange shrink-0" />
                          {topComp.competitor} {formatDelta(topComp.competitor_total_sov_delta_pp)} in{" "}
                          {topComp.city}
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-black/[0.035] border border-black/[0.05] text-text-secondary text-[12px] font-medium">
                        <Store className="w-3.5 h-3.5 text-text-tertiary" />
                        {summary.active_stores_count} Active Stores
                      </span>
                      <button
                        type="button"
                        onClick={() => setTrustOpen(true)}
                        className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-black/[0.035] hover:bg-black/[0.06] border border-black/[0.05] text-text-secondary text-[12px] font-medium transition-colors"
                      >
                        <span className="w-2 h-2 rounded-full bg-system-green shrink-0" />
                        {summary.trust.top8_coverage_pct.toFixed(0)}% Top-8 Validated
                      </button>
                    </div>
                  )}
                </div>
              </div>

              <div className="w-full md:w-auto shrink-0 grid grid-cols-2 md:flex md:flex-col gap-2">
                <button
                  type="button"
                  onClick={handleExportBrief}
                  className="px-4 py-2 rounded-full bg-system-blue hover:bg-primary text-white text-[12px] font-semibold shadow-[0_2px_8px_rgba(0,122,255,0.25)] flex items-center justify-center gap-1.5 transition-colors whitespace-nowrap"
                >
                  <BounceSymbol trigger={exportBounce}>
                    <Share2 className="w-3.5 h-3.5" />
                  </BounceSymbol>
                  <span>Export Brief</span>
                </button>
                <button
                  type="button"
                  onClick={() => setTrustOpen(true)}
                  className="px-4 py-2 rounded-full bg-black/[0.05] hover:bg-black/10 text-text-primary text-[12px] font-semibold flex items-center justify-center gap-1.5 transition-colors whitespace-nowrap"
                >
                  <span>Audit Run</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </section>

          {/* 2. 4-COLUMN BENTO KPI STRIP */}
          <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5 sm:gap-5">
            {/* KPI 1: Organic Top-8 SOV */}
            <div className="rounded-bento bg-surface-card border border-black/[0.06] p-6 shadow-bento flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-semibold text-text-secondary whitespace-nowrap">
                  Organic Top-8 SOV
                </span>
                {deltas && (
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap shrink-0 tnum ${
                      deltas.organic_sov_pp < 0
                        ? "bg-system-red/10 text-system-red"
                        : "bg-system-green/10 text-secondary"
                    }`}
                  >
                    {formatDelta(deltas.organic_sov_pp)}
                  </span>
                )}
              </div>
              <div className="tnum">
                <div className="flex items-baseline gap-2">
                  <span className="text-[32px] font-bold tracking-[-0.03em] text-text-primary">
                    {latest ? `${latest.organic_sov_pct.toFixed(2)}%` : "—"}
                  </span>
                  <span className="text-[11px] text-text-tertiary">
                    was {base ? `${base.organic_sov_pct.toFixed(2)}%` : "—"}
                  </span>
                </div>
                <p className="text-[11px] text-text-tertiary mt-1">
                  Earned first-screen share (vol-weighted)
                </p>
              </div>
              <div className="w-full bg-black/[0.05] rounded-full h-1.5 overflow-hidden">
                <div
                  className="bg-system-blue h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, latest?.organic_sov_pct ?? 0)}%` }}
                />
              </div>
            </div>

            {/* KPI 2: Sponsored Top-8 SOV */}
            <div className="rounded-bento bg-surface-card border border-black/[0.06] p-6 shadow-bento flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-semibold text-text-secondary whitespace-nowrap">
                  Sponsored Top-8 SOV
                </span>
                {deltas && (
                  <span className="px-2.5 py-0.5 rounded-full bg-system-orange/15 text-tertiary text-[11px] font-semibold whitespace-nowrap shrink-0 tnum">
                    {formatDelta(deltas.sponsored_sov_pp)}
                  </span>
                )}
              </div>
              <div className="tnum">
                <div className="flex items-baseline gap-2">
                  <span className="text-[32px] font-bold tracking-[-0.03em] text-text-primary">
                    {latest ? `${latest.sponsored_sov_pct.toFixed(2)}%` : "—"}
                  </span>
                  <span className="text-[11px] text-text-tertiary">
                    {latest ? `${latest.sponsored_slots} paid slots` : ""}
                  </span>
                </div>
                <p className="text-[11px] text-text-tertiary mt-1">
                  Paid ad slots (1 &amp; 5) — strictly separated
                </p>
              </div>
              <div className="w-full bg-black/[0.05] rounded-full h-1.5 overflow-hidden">
                <div
                  className="bg-system-orange h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, (latest?.sponsored_sov_pct ?? 0) * 5)}%` }}
                />
              </div>
            </div>

            {/* KPI 3: Top-8 DCG */}
            <div className="rounded-bento bg-surface-card border border-black/[0.06] p-6 shadow-bento flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-semibold text-text-secondary whitespace-nowrap">
                  Top-8 Rank Quality (DCG)
                </span>
                {deltas && (
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap shrink-0 tnum ${
                      deltas.top8_dcg < 0
                        ? "bg-system-red/10 text-system-red"
                        : "bg-system-green/10 text-secondary"
                    }`}
                  >
                    {formatDelta(deltas.top8_dcg, "", 3)}
                  </span>
                )}
              </div>
              <div className="tnum">
                <div className="flex items-baseline gap-2">
                  <span className="text-[32px] font-bold tracking-[-0.03em] text-text-primary">
                    {latest ? latest.top8_dcg.toFixed(4) : "—"}
                  </span>
                  <span className="text-[11px] text-text-tertiary">
                    {latest?.avg_top8_rank ? `avg #${latest.avg_top8_rank}` : ""}
                  </span>
                </div>
                <p className="text-[11px] text-text-tertiary mt-1">
                  Discounted Cumulative Gain inside slots 1–8
                </p>
              </div>
              <div className="w-full bg-black/[0.05] rounded-full h-1.5 overflow-hidden">
                <div
                  className="bg-system-red h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, ((latest?.top8_dcg ?? 0) / 1.4) * 100)}%` }}
                />
              </div>
            </div>

            {/* KPI 4: Top-8 In-Stock Rate */}
            <div className="rounded-bento bg-surface-card border border-black/[0.06] p-6 shadow-bento flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-semibold text-text-secondary whitespace-nowrap">
                  Top-8 In-Stock Rate
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-system-red/10 text-system-red text-[11px] font-bold whitespace-nowrap shrink-0 tnum">
                  {summary ? `${summary.stock_first.total_oos_appearances} OOS` : "—"}
                </span>
              </div>
              <div className="tnum">
                <div className="flex items-baseline gap-2">
                  <span className="text-[32px] font-bold tracking-[-0.03em] text-text-primary">
                    {latest?.in_stock_pct != null ? `${latest.in_stock_pct.toFixed(1)}%` : "—"}
                  </span>
                  <span
                    className={`text-[11px] font-semibold ${
                      (latest?.in_stock_pct ?? 100) < 95 ? "text-system-red" : "text-secondary"
                    }`}
                  >
                    {(latest?.in_stock_pct ?? 100) < 95 ? "Below 95% target" : "Healthy"}
                  </span>
                </div>
                <p className="text-[11px] text-text-tertiary mt-1">
                  Checked first before blaming competition
                </p>
              </div>
              <div className="w-full bg-black/[0.05] rounded-full h-1.5 overflow-hidden">
                <div
                  className="bg-system-green h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, latest?.in_stock_pct ?? 0)}%` }}
                />
              </div>
            </div>
          </section>

          {/* 3. STOCK-FIRST ALERT BANNER (ALWAYS ABOVE COMPETITOR ATTRIBUTION) */}
          {topOos && (
            <section className="rounded-bento bg-system-red/[0.05] border border-system-red/15 p-4 sm:p-5 shadow-[0_4px_20px_rgba(255,59,48,0.06)] flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
              <div className="flex items-start sm:items-center gap-3 sm:gap-3.5 min-w-0">
                <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-full bg-system-red/15 text-system-red flex items-center justify-center shrink-0">
                  <PackageX className="w-4 h-4 sm:w-5 sm:h-5" />
                </div>
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-full bg-system-red text-white text-[11px] font-semibold uppercase tracking-wide">
                      STOCK-FIRST CHECK
                    </span>
                    <span className="text-[15px] sm:text-[16px] font-semibold text-text-primary">
                      Hero SKU Out of Stock: {topOos.title} ({topOos.product_id})
                    </span>
                  </div>
                  <p className="text-[12.5px] sm:text-[13px] text-text-secondary tnum">
                    OOS across <strong className="text-text-primary">{oosStoresText || topOos.store_id}</strong>{" "}
                    on <strong>&lsquo;{topOos.keyword}&rsquo;</strong> ({topOos.monthly_searches.toLocaleString()} monthly
                    searches) · {topOos.oos_days} OOS days recorded ({topOos.first_oos_day}–{topOos.latest_oos_day}) — fix
                    availability before raising ad bids.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => openDrilldown(topOos.keyword, topOos.store_id, summary?.latest_day)}
                className="w-full md:w-auto justify-center px-4 py-2 rounded-full bg-white text-system-red text-[12px] font-semibold shadow-sm hover:bg-system-red/10 transition-colors flex items-center gap-1.5 shrink-0"
              >
                <span>Inspect Stores</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </section>
          )}

          {/* 4. 2-COLUMN BENTO ROW: 14-DAY CHART + COMPETITOR ENCROACHMENT */}
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5 items-stretch">
            <VisibilityTrendCard
              daily={trends?.daily ?? []}
              baselineOrgPct={base?.organic_sov_pct ?? 0}
              baselineDcg={base?.top8_dcg ?? 0}
              latestOrgPct={latest?.organic_sov_pct ?? 0}
              latestSponPct={latest?.sponsored_sov_pct ?? 0}
              latestDcg={latest?.top8_dcg ?? 0}
              onSelectDay={(d) => openDrilldown(topOos?.keyword ?? "protein bar", topOos?.store_id ?? "S04", d)}
            />

            <div className="lg:col-span-5 rounded-bento bg-surface-card border border-black/[0.06] p-4 sm:p-6 shadow-bento flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-text-primary">
                    Competitor Encroachment
                  </h2>
                  <span className="px-2.5 py-0.5 rounded-full bg-black/[0.05] text-text-secondary text-[11px] font-semibold">
                    Slots 1–8
                  </span>
                </div>
                <p className="text-[12px] text-text-secondary mt-0.5">
                  Who gained Peakfuel&apos;s slots, where, and since when (Week 2 vs Week 1)
                </p>
              </div>

              <div className="space-y-3">
                {(summary?.competitor_attribution ?? []).length === 0 ? (
                  <div className="rounded-nested bg-canvas-background p-4 text-[13px] text-text-secondary">
                    No significant competitor Top-8 displacement (&gt;3 pp gain while Peakfuel dropped)
                    in {city}.
                  </div>
                ) : (
                  (summary?.competitor_attribution ?? []).slice(0, 3).map((comp, idx) => (
                    <button
                      key={`${comp.competitor}-${comp.city}-${comp.keyword}`}
                      type="button"
                      onClick={() => openDrilldown(comp.keyword, comp.stores[0], comp.started_from_day)}
                      className="w-full text-left p-4 rounded-nested bg-canvas-background hover:bg-black/[0.04] transition-colors space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <span
                            className={`w-6 h-6 rounded-full text-[11px] font-bold flex items-center justify-center tnum ${
                              idx === 0
                                ? "bg-system-orange/15 text-tertiary"
                                : "bg-black/10 text-text-secondary"
                            }`}
                          >
                            {idx + 1}
                          </span>
                          <div>
                            <span className="text-[15px] font-semibold text-text-primary">
                              {comp.competitor}
                            </span>
                            <span className="ml-2 text-[11px] text-text-tertiary">
                              {comp.city} · {comp.stores.length} stores
                            </span>
                          </div>
                        </div>
                        <span className="text-[15px] font-bold text-system-red tnum">
                          {formatDelta(comp.competitor_total_sov_delta_pp)}
                        </span>
                      </div>
                      <p className="text-[12px] text-text-secondary leading-snug tnum">
                        {formatDelta(comp.competitor_sponsored_sov_delta_pp)} Sponsored /{" "}
                        {formatDelta(comp.competitor_organic_sov_delta_pp)} Organic on{" "}
                        <strong className="text-text-primary">&lsquo;{comp.keyword}&rsquo;</strong>{" "}
                        starting <strong className="text-text-primary">{comp.started_from_day}</strong>{" "}
                        (Peakfuel {formatDelta(comp.peakfuel_total_sov_delta_pp)}).
                      </p>
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            comp.attributed_cause.includes("stock_oos")
                              ? "bg-system-red/10 text-system-red"
                              : "bg-system-orange/15 text-tertiary"
                          }`}
                        >
                          {comp.attributed_cause.includes("stock_oos")
                            ? "Peakfuel OOS present"
                            : "Ad / Rank displacement"}
                        </span>
                        <span className="text-[11px] text-text-tertiary truncate">
                          {comp.monthly_searches.toLocaleString()} searches/mo
                        </span>
                      </div>
                    </button>
                  ))
                )}
              </div>

              <button
                type="button"
                onClick={() => openDrilldown(topComp?.keyword ?? "protein bar", topComp?.stores[0] ?? "S04")}
                className="w-full py-2.5 rounded-full bg-black/[0.05] hover:bg-black/10 text-[12px] font-semibold text-text-primary flex items-center justify-center gap-1 transition-colors"
              >
                <span>Inspect Top Displaced SERP</span>
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </section>

          {/* 5. KEYWORD & STORE PERFORMANCE TABLE */}
          <section className="rounded-bento bg-surface-card border border-black/[0.06] p-4 sm:p-6 shadow-bento space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-[18px] sm:text-[20px] font-semibold tracking-[-0.02em] text-text-primary">
                    Keyword Performance
                  </h2>
                  <span className="px-2.5 py-0.5 rounded-full bg-black/[0.05] text-text-tertiary text-[11px] font-semibold tnum">
                    {allKeywords.length} Tracked Keywords
                  </span>
                </div>
                <p className="text-[12px] text-text-secondary mt-0.5">
                  Sorted by monthly search volume — tap any keyword to inspect store SERPs
                </p>
              </div>
              <span className="px-3 py-1.5 rounded-full bg-black/[0.05] text-[11px] font-medium text-text-secondary self-start sm:self-auto">
                Scope: {city} · Week 2 vs Week 1 deltas
              </span>
            </div>

            {/* Mobile Inset Cards (< md) */}
            <div className="md:hidden space-y-2.5 tnum">
              {(keywordsResp?.keywords ?? []).map((kw) => {
                const weightPct =
                  totalSearchVolume > 0
                    ? ((kw.monthly_searches / totalSearchVolume) * 100).toFixed(1)
                    : "0.0";
                const inStock = kw.overall.in_stock_pct;
                const isEmptyCity = kw.overall.measured_slices === 0;
                return (
                  <button
                    key={kw.keyword}
                    type="button"
                    onClick={() => openDrilldown(kw.keyword)}
                    className="w-full text-left rounded-nested bg-canvas-background border border-black/[0.05] p-3.5 space-y-2.5 active:scale-[0.99] transition-transform"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[15px] font-semibold text-text-primary truncate">
                          {kw.keyword}
                        </div>
                        <div className="text-[11px] text-text-tertiary">
                          {kw.monthly_searches.toLocaleString()}/mo · {weightPct}% wt
                          {kw.top_competitor ? ` · ${kw.top_competitor}` : ""}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {isEmptyCity ? (
                          <span className="px-2 py-0.5 rounded-full bg-black/[0.06] text-text-secondary text-[10px] font-semibold">
                            0 Supply
                          </span>
                        ) : inStock == null ? (
                          <span className="px-2 py-0.5 rounded-full bg-black/[0.05] text-text-tertiary text-[10px] font-semibold">
                            No SKUs
                          </span>
                        ) : inStock < 90 ? (
                          <span className="px-2 py-0.5 rounded-full bg-system-red/10 text-system-red text-[10px] font-semibold">
                            {inStock.toFixed(1)}% OOS
                          </span>
                        ) : inStock < 94 ? (
                          <span className="px-2 py-0.5 rounded-full bg-system-orange/15 text-tertiary text-[10px] font-semibold">
                            {inStock.toFixed(1)}% Low
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-system-green/10 text-secondary text-[10px] font-semibold">
                            {inStock.toFixed(1)}% OK
                          </span>
                        )}
                        <ChevronRight className="w-4 h-4 text-text-tertiary" />
                      </div>
                    </div>
                    <div className="grid grid-cols-3 gap-2 pt-2 border-t border-black/[0.05] text-[12px]">
                      <div>
                        <span className="block text-[10px] text-text-tertiary uppercase">Org Top-8</span>
                        <span className="font-semibold text-text-primary">
                          {isEmptyCity ? "—" : `${kw.recent.organic_sov_pct.toFixed(1)}%`}
                        </span>
                        {!isEmptyCity && (
                          <span
                            className={`ml-1 text-[10px] font-semibold ${
                              kw.organic_sov_delta_pp < -1
                                ? "text-system-red"
                                : kw.organic_sov_delta_pp > 1
                                  ? "text-secondary"
                                  : "text-text-tertiary"
                            }`}
                          >
                            {formatDelta(kw.organic_sov_delta_pp, "", 1)}
                          </span>
                        )}
                      </div>
                      <div>
                        <span className="block text-[10px] text-text-tertiary uppercase">Spon Top-8</span>
                        <span className="font-semibold text-text-primary">
                          {isEmptyCity ? "—" : `${kw.recent.sponsored_sov_pct.toFixed(1)}%`}
                        </span>
                      </div>
                      <div className="text-right">
                        <span className="block text-[10px] text-text-tertiary uppercase">DCG</span>
                        <span className="font-semibold text-text-primary">
                          {isEmptyCity ? "—" : kw.recent.top8_dcg.toFixed(2)}
                        </span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="hidden md:block overflow-x-auto">
              <div className="min-w-[760px] divide-y divide-black/[0.05] bg-canvas-background rounded-nested p-2 tnum">
                <div className="grid grid-cols-12 px-4 py-2.5 text-[11px] font-semibold text-text-tertiary uppercase tracking-wider">
                  <div className="col-span-4">Keyword · Monthly Searches</div>
                  <div className="col-span-2 text-right">Org Top-8</div>
                  <div className="col-span-2 text-right">Spon Top-8</div>
                  <div className="col-span-1 text-right">DCG</div>
                  <div className="col-span-2 text-right">In-Stock / Status</div>
                  <div className="col-span-1 text-center">SERP</div>
                </div>

                {(keywordsResp?.keywords ?? []).map((kw) => {
                  const weightPct =
                    totalSearchVolume > 0
                      ? ((kw.monthly_searches / totalSearchVolume) * 100).toFixed(1)
                      : "0.0";
                  const inStock = kw.overall.in_stock_pct;
                  const isEmptyCity = kw.overall.measured_slices === 0;
                  return (
                    <button
                      key={kw.keyword}
                      type="button"
                      onClick={() => openDrilldown(kw.keyword)}
                      className="w-full text-left grid grid-cols-12 px-4 py-3.5 items-center hover:bg-surface-card rounded-xl transition-colors group"
                    >
                      <div className="col-span-4 flex flex-col">
                        <span className="text-[15px] font-semibold text-text-primary group-hover:text-system-blue transition-colors">
                          {kw.keyword}
                        </span>
                        <span className="text-[11px] text-text-tertiary">
                          {kw.monthly_searches.toLocaleString()}/mo · {weightPct}% weight
                          {kw.top_competitor ? ` · Top rival: ${kw.top_competitor}` : ""}
                        </span>
                      </div>
                      <div className="col-span-2 text-right">
                        <span className="text-[14px] font-semibold text-text-primary">
                          {isEmptyCity ? "—" : `${kw.recent.organic_sov_pct.toFixed(1)}%`}
                        </span>
                        {!isEmptyCity && (
                          <span
                            className={`block text-[11px] font-semibold ${
                              kw.organic_sov_delta_pp < -1
                                ? "text-system-red"
                                : kw.organic_sov_delta_pp > 1
                                  ? "text-secondary"
                                  : "text-text-tertiary"
                            }`}
                          >
                            {formatDelta(kw.organic_sov_delta_pp)}
                          </span>
                        )}
                      </div>
                      <div className="col-span-2 text-right">
                        <span className="text-[14px] font-semibold text-text-primary">
                          {isEmptyCity ? "—" : `${kw.recent.sponsored_sov_pct.toFixed(1)}%`}
                        </span>
                        {!isEmptyCity && (
                          <span className="block text-[11px] text-text-tertiary">
                            {formatDelta(kw.sponsored_sov_delta_pp)}
                          </span>
                        )}
                      </div>
                      <div className="col-span-1 text-right text-[14px] font-semibold text-text-primary">
                        {isEmptyCity ? "—" : kw.recent.top8_dcg.toFixed(2)}
                      </div>
                      <div className="col-span-2 text-right">
                        {isEmptyCity ? (
                          <span className="px-2.5 py-0.5 rounded-full bg-black/[0.06] text-text-secondary text-[11px] font-semibold">
                            0 Supply (total=0)
                          </span>
                        ) : inStock == null ? (
                          <span className="px-2.5 py-0.5 rounded-full bg-black/[0.05] text-text-tertiary text-[11px] font-semibold">
                            No Peakfuel SKUs
                          </span>
                        ) : inStock < 90 ? (
                          <span className="px-2.5 py-0.5 rounded-full bg-system-red/10 text-system-red text-[11px] font-semibold">
                            {inStock.toFixed(1)}% OOS alert
                          </span>
                        ) : inStock < 94 ? (
                          <span className="px-2.5 py-0.5 rounded-full bg-system-orange/15 text-tertiary text-[11px] font-semibold">
                            {inStock.toFixed(1)}% Low stock
                          </span>
                        ) : (
                          <span className="px-2.5 py-0.5 rounded-full bg-system-green/10 text-secondary text-[11px] font-semibold">
                            {inStock.toFixed(1)}% Healthy
                          </span>
                        )}
                      </div>
                      <div className="col-span-1 flex justify-center text-text-tertiary group-hover:text-text-primary">
                        <ChevronRight className="w-4 h-4" />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </section>

          {/* 6. STORE FILL-RATE & S07 EXCLUSION CARDS */}
          <section className="grid grid-cols-1 md:grid-cols-3 gap-3.5 sm:gap-5">
            {visibleStores.map((st) => (
              <button
                key={st.store_id}
                type="button"
                onClick={() => openDrilldown(topOos?.keyword ?? "protein bar", st.store_id)}
                className="text-left rounded-bento bg-surface-card border border-black/[0.06] p-5 shadow-bento hover:shadow-bento-hover transition-all space-y-2 tnum"
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-text-secondary">
                    {st.store_id} · {st.name} ({st.city})
                  </span>
                  <span
                    className={`w-2 h-2 rounded-full ${
                      st.is_duplicate_alias
                        ? "bg-system-blue"
                        : (st.overall.in_stock_pct ?? 100) < 90
                          ? "bg-system-red"
                          : "bg-system-green"
                    }`}
                  />
                </div>
                <div className="text-[20px] font-semibold text-text-primary">
                  {st.is_duplicate_alias
                    ? "Excluded Cleanly"
                    : st.overall.in_stock_pct != null
                      ? `${st.overall.in_stock_pct.toFixed(1)}% In-Stock`
                      : "—"}
                </div>
                <p className="text-[12px] text-text-secondary leading-relaxed">
                  {st.is_duplicate_alias
                    ? "Duplicate alias of S03 Indiranagar (3,388 identical rows); excluded from city & overall rollups."
                    : `Org Top-8 SOV ${st.recent.organic_sov_pct.toFixed(1)}% (${formatDelta(
                        st.organic_sov_delta_pp
                      )} vs W1) · ${st.overall.oos_slots} OOS Top-8 slots${
                        st.partial_pages_2_3_slices > 0
                          ? ` · ${st.partial_pages_2_3_slices} partial 502s on Nov 9`
                          : ""
                      }.`}
                </p>
              </button>
            ))}
          </section>
        </div>
      </main>

      <FloatingAskBar onAsk={handleAsk} />

      <AskDrawer
        open={askOpen}
        onClose={() => setAskOpen(false)}
        thread={askThread}
        onSubmitQuestion={handleAsk}
      />

      <DrilldownModal
        open={drilldown.open}
        onClose={() => setDrilldown((prev) => ({ ...prev, open: false }))}
        keyword={drilldown.keyword}
        initialStoreId={drilldown.storeId}
        initialDay={drilldown.day}
        stores={storesResp?.stores ?? []}
        days={allDays}
        allKeywords={allKeywords}
      />

      <TrustModal
        open={trustOpen}
        onClose={() => setTrustOpen(false)}
        trust={trust}
      />
    </div>
  );
}
