"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, X } from "lucide-react";
import { fetchDrilldown } from "@/lib/api";
import type { DrilldownResponse, SerpItem, StoreItem } from "@/lib/types";
import { VariableSignalSymbol } from "./SymbolEffects";

interface DrilldownModalProps {
  open: boolean;
  onClose: () => void;
  keyword: string;
  initialStoreId: string;
  initialDay: string;
  stores: StoreItem[];
  days: string[];
  allKeywords: string[];
}

function shortDate(day: string): string {
  const parts = day.split("-");
  return parts.length === 3 ? `Nov ${parts[2]}` : day;
}

function SerpCard({ item }: { item: SerpItem }) {
  const isPeakfuel = item.brand === "Peakfuel";
  const isOos = !item.in_stock;
  const discountPct =
    item.mrp > item.price ? Math.round(((item.mrp - item.price) / item.mrp) * 100) : 0;

  return (
    <div
      className={`rounded-nested p-4 flex flex-col justify-between gap-3 border transition-all ${
        isPeakfuel
          ? isOos
            ? "bg-system-red/[0.04] border-system-red/40 shadow-sm"
            : "bg-system-blue/[0.04] border-system-blue/40 shadow-sm"
          : "bg-canvas-background/80 border-black/[0.06]"
      }`}
    >
      <div className="space-y-2.5">
        {/* Top Row: Rank + Sponsored/Organic + Stock */}
        <div className="flex items-center justify-between gap-1.5 flex-wrap">
          <div className="flex items-center gap-1.5">
            <span
              className={`px-2 py-0.5 rounded-full text-[11px] font-bold tnum ${
                isPeakfuel
                  ? "bg-system-blue text-white"
                  : "bg-black/[0.07] text-text-primary"
              }`}
            >
              #{item.position}
            </span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wide ${
                item.sponsored
                  ? "bg-system-orange/15 text-tertiary"
                  : "bg-black/[0.05] text-text-secondary"
              }`}
            >
              {item.sponsored ? "Sponsored" : "Organic"}
            </span>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
              item.in_stock
                ? "bg-system-green/15 text-secondary"
                : "bg-system-red/15 text-system-red"
            }`}
          >
            {item.in_stock ? "In Stock" : "Out of Stock"}
          </span>
        </div>

        {/* Clean Typographic Brand Badge + Product Title (replaces broken image boxes) */}
        <div className="flex items-start gap-2.5">
          <div
            className={`w-9 h-9 rounded-xl flex items-center justify-center text-[12px] font-bold shrink-0 ${
              isPeakfuel
                ? "bg-system-blue/15 text-system-blue"
                : "bg-white border border-black/[0.06] text-text-secondary"
            }`}
          >
            {item.brand.slice(0, 2).toUpperCase()}
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-text-tertiary">
              {item.brand}
            </div>
            <div className="text-[13px] font-semibold text-text-primary leading-snug line-clamp-2">
              {item.title}
            </div>
          </div>
        </div>
      </div>

      {/* Price Footer */}
      <div className="flex items-baseline justify-between pt-2 border-t border-black/[0.05] tnum">
        <div className="flex items-baseline gap-1.5">
          <span className="text-[15px] font-bold text-text-primary">₹{item.price}</span>
          {discountPct > 0 && (
            <span className="text-[11px] text-text-tertiary line-through">₹{item.mrp}</span>
          )}
        </div>
        <span className="text-[11px] font-medium text-text-tertiary">
          {discountPct > 0 ? `${discountPct}% off` : item.product_id}
        </span>
      </div>
    </div>
  );
}

export function DrilldownModal({
  open,
  onClose,
  keyword: initialKeyword,
  initialStoreId,
  initialDay,
  stores,
  days,
  allKeywords,
}: DrilldownModalProps) {
  const [keyword, setKeyword] = useState(initialKeyword);
  const [storeId, setStoreId] = useState(initialStoreId);
  const [day, setDay] = useState(initialDay);
  const [data, setData] = useState<DrilldownResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setKeyword(initialKeyword);
    setStoreId(initialStoreId);
    setDay(initialDay);
  }, [open, initialKeyword, initialStoreId, initialDay]);

  useEffect(() => {
    if (!open || !keyword || !storeId || !day) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchDrilldown({ keyword, store_id: storeId, day, include_alias: true })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, keyword, storeId, day]);

  if (!open) return null;

  const activeSlice = data?.slices[0];
  const activeStore = stores.find((s) => s.store_id === storeId);
  const results = data?.results ?? [];
  const top8 = results.filter((r) => r.position <= 8);
  const belowFold = results.filter((r) => r.position > 8);
  const peakfuelTop8 = top8.filter((r) => r.brand === "Peakfuel").length;
  const peakfuelOosTop8 = top8.filter((r) => r.brand === "Peakfuel" && !r.in_stock).length;
  const isNov9Partial =
    activeSlice && activeSlice.top8_valid && !activeSlice.full_serp_valid;
  const isLegitEmpty = activeSlice && activeSlice.expected_total === 0;

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/25 backdrop-blur-md p-2.5 sm:p-6 flex items-start justify-center">
      <div className="w-full max-w-[1140px] bg-surface-card rounded-[22px] sm:rounded-sheet shadow-sheet border border-black/[0.06] p-4 sm:p-8 space-y-5 sm:space-y-6 my-2 sm:my-4 sf-appear">
        {/* Header */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-2.5 py-0.5 rounded-full bg-system-blue/10 text-system-blue text-[11px] font-semibold uppercase tracking-wide">
                QuickShelf SERP Drill-Down
              </span>
              <span className="text-[12px] text-text-secondary">
                {activeStore ? `${activeStore.store_id} ${activeStore.name} · ${activeStore.city}` : storeId}
              </span>
              {activeSlice?.is_duplicate_alias && (
                <span className="px-2 py-0.5 rounded-full bg-system-blue/10 text-system-blue text-[11px] font-semibold">
                  Duplicate Alias of S03
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2 sm:gap-3">
              <select
                aria-label="Select keyword"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                className="max-w-full text-[20px] sm:text-[24px] font-bold tracking-tight text-text-primary bg-transparent border-b border-black/10 focus:outline-none focus:border-system-blue pr-2"
              >
                {allKeywords.map((kw) => (
                  <option key={kw} value={kw}>
                    {kw}
                  </option>
                ))}
              </select>
              {activeSlice && (
                <span className="text-[13px] text-text-secondary tnum">
                  · Total results: {activeSlice.expected_total ?? "unmeasured"} · Pages fetched:{" "}
                  {activeSlice.pages_fetched}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 self-start lg:self-center">
            {top8.length > 0 && (
              <div className="px-3.5 py-1.5 rounded-2xl bg-surface-container-low text-[12px] tnum">
                <span className="text-text-secondary">Peakfuel Top-8: </span>
                <strong className="text-text-primary">
                  {peakfuelTop8}/{top8.length}
                </strong>
                {peakfuelOosTop8 > 0 && (
                  <span className="ml-1.5 text-system-red font-semibold">
                    ({peakfuelOosTop8} OOS)
                  </span>
                )}
              </div>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close drilldown"
              className="w-9 h-9 rounded-full bg-surface-container hover:bg-surface-container-high flex items-center justify-center text-text-secondary hover:text-text-primary transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Store Selector Pills */}
        <div className="space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-text-tertiary">
            Store Node
          </div>
          <div className="flex flex-nowrap sm:flex-wrap items-center gap-1.5 overflow-x-auto no-scrollbar p-1.5 rounded-2xl bg-surface-container-low">
            {stores.map((s) => {
              const active = s.store_id === storeId;
              const lowStock = (s.overall.in_stock_pct ?? 100) < 90;
              return (
                <button
                  key={s.store_id}
                  type="button"
                  onClick={() => setStoreId(s.store_id)}
                  className={`shrink-0 whitespace-nowrap px-3 py-1.5 rounded-full text-[12px] font-semibold transition-all flex items-center gap-1.5 ${
                    active
                      ? "bg-surface-card text-text-primary shadow-pill"
                      : "text-text-secondary hover:text-text-primary"
                  }`}
                >
                  {lowStock && !s.is_duplicate_alias && (
                    <span className="w-1.5 h-1.5 rounded-full bg-system-red" />
                  )}
                  <span>
                    {s.store_id} {s.name}
                  </span>
                  {s.is_duplicate_alias && (
                    <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-system-blue/10 text-system-blue">
                      Alias
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* 14-Day Pill Selector */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-text-tertiary">
              Capture Date
            </span>
            {isNov9Partial && (
              <span className="text-[11px] font-semibold text-tertiary flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-system-orange" />
                2026-11-09: Top-8 valid · Pages 2–3 failed (502)
              </span>
            )}
          </div>
          <div className="flex items-center gap-1.5 overflow-x-auto p-1.5 rounded-2xl bg-surface-container-low">
            {days.map((d) => {
              const active = d === day;
              const isAffectedNov9 =
                d === "2026-11-09" &&
                ["S01", "S02", "S04", "S05", "S06"].includes(storeId) &&
                keyword !== "matcha powder";
              return (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDay(d)}
                  className={`shrink-0 px-3 py-1.5 rounded-xl text-[12px] font-semibold transition-all flex items-center gap-1.5 tnum ${
                    active
                      ? "bg-surface-card text-text-primary shadow-pill"
                      : "text-text-secondary hover:bg-surface-card/60"
                  }`}
                >
                  {isAffectedNov9 && <span className="w-1.5 h-1.5 rounded-full bg-system-orange" />}
                  <span>{shortDate(d)}</span>
                  {isAffectedNov9 && (
                    <span className="text-[10px] px-1.5 rounded-full bg-system-orange/15 text-tertiary">
                      Partial 502
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {loading && (
          <div className="py-12 flex items-center justify-center gap-3 text-[13px] text-text-secondary">
            <VariableSignalSymbol isActive={true} className="w-4 h-4 text-system-blue" />
            <span>Loading SERP positions for {keyword} at {storeId}...</span>
          </div>
        )}

        {error && (
          <div className="rounded-nested bg-system-red/10 p-4 text-[13px] text-system-red">
            Failed to load drilldown: {error}
          </div>
        )}

        {!loading && !error && (
          <>
            {isLegitEmpty ? (
              <div className="rounded-bento bg-surface-container-low p-8 text-center space-y-2">
                <CheckCircle2 className="w-8 h-8 text-system-green mx-auto" />
                <h3 className="text-[17px] font-semibold text-text-primary">
                  Legitimate Empty Search (`total = 0`)
                </h3>
                <p className="text-[13px] text-text-secondary max-w-xl mx-auto">
                  QuickShelf returned a valid HTTP 200 response with <code>total: 0</code> for{" "}
                  <strong>{keyword}</strong> at <strong>{storeId}</strong> on{" "}
                  <strong>{day}</strong>. No products are stocked in this city for this query.
                </p>
              </div>
            ) : (
              <>
                {/* Section A: First Screen (Slots 1-8) */}
                <section className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <h3 className="text-[17px] font-semibold text-text-primary">
                        First Screen (Slots 1–8)
                      </h3>
                      <span className="px-2.5 py-0.5 rounded-full bg-system-green/10 text-secondary text-[11px] font-semibold">
                        100% Measured Page 1
                      </span>
                    </div>
                    <span className="text-[12px] text-text-tertiary">
                      Blue border = Peakfuel · Red border = Peakfuel OOS
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                    {top8.map((item) => (
                      <SerpCard key={`${item.position}-${item.product_id}`} item={item} />
                    ))}
                  </div>
                </section>

                {/* Section B: Below the Fold (Positions 9-24) */}
                <section className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-[17px] font-semibold text-text-primary">
                      Below the Fold (Positions 9–24)
                    </h3>
                    <span className="text-[12px] text-text-tertiary tnum">
                      {belowFold.length} slot(s) recorded
                    </span>
                  </div>

                  {isNov9Partial ? (
                    <div className="rounded-bento bg-system-orange/[0.06] border border-system-orange/25 p-7 text-center space-y-3">
                      <div className="w-11 h-11 rounded-full bg-system-orange/15 text-system-orange flex items-center justify-center mx-auto">
                        <ShieldAlert className="w-5 h-5" />
                      </div>
                      <h4 className="text-[18px] font-semibold text-text-primary">
                        Pages 2–3 Not Measured on {day} ({activeSlice?.last_error ?? "502 upstream_unavailable"})
                      </h4>
                      <p className="text-[13px] text-text-secondary max-w-2xl mx-auto leading-relaxed">
                        Page 1 (Positions 1–8) succeeded cleanly and remains included in Top-8 SOV
                        and DCG metrics. Pages 2–3 returned HTTP 502 and are explicitly excluded from
                        full-SERP denominators rather than imputed as zero.
                      </p>
                      <div className="flex flex-wrap items-center justify-center gap-2 pt-1 text-[12px] font-semibold tnum">
                        <span className="px-3 py-1 rounded-full bg-white text-secondary shadow-sm">
                          Top-8 Valid: 100%
                        </span>
                        <span className="px-3 py-1 rounded-full bg-white text-tertiary shadow-sm">
                          Pages 2–3 Status: Unmeasured
                        </span>
                        <span className="px-3 py-1 rounded-full bg-white text-system-blue shadow-sm">
                          Policy: Strict No-Imputation
                        </span>
                      </div>
                    </div>
                  ) : belowFold.length === 0 ? (
                    <div className="rounded-nested bg-surface-container-low p-5 text-[13px] text-text-secondary flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-text-tertiary" />
                      <span>No additional results beyond Position 8 for this slice.</span>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                      {belowFold.map((item) => (
                        <SerpCard key={`${item.position}-${item.product_id}`} item={item} />
                      ))}
                    </div>
                  )}
                </section>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
