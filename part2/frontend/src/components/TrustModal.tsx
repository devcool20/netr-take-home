"use client";

import React, { useState } from "react";
import { CheckCircle2, CloudOff, Download, Search, Store, X } from "lucide-react";
import type { TrustReport } from "@/lib/types";
import { BounceSymbol } from "./SymbolEffects";

interface TrustModalProps {
  open: boolean;
  onClose: () => void;
  trust: TrustReport | null;
}

function RingGauge({
  pct,
  label,
  colorClass,
}: {
  pct: number;
  label: string;
  colorClass: string;
}) {
  const radius = 40;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - Math.max(0, Math.min(100, pct)) / 100);
  return (
    <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
      <svg className="w-24 h-24 -rotate-90" viewBox="0 0 96 96">
        <circle
          cx="48"
          cy="48"
          r={radius}
          fill="transparent"
          stroke="currentColor"
          strokeWidth="8"
          className="text-surface-variant/70"
        />
        <circle
          cx="48"
          cy="48"
          r={radius}
          fill="transparent"
          stroke="currentColor"
          strokeWidth="8"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className={`${colorClass} transition-all duration-700 ease-out`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center tnum">
        <span className="text-[16px] font-bold text-text-primary">{pct.toFixed(1)}%</span>
        <span className="text-[11px] font-medium text-text-tertiary">{label}</span>
      </div>
    </div>
  );
}

export function TrustModal({ open, onClose, trust }: TrustModalProps) {
  const [downloadBounce, setDownloadBounce] = useState(0);

  if (!open || !trust) return null;

  const cov = trust.coverage;
  const top8ValidCount =
    cov.complete_non_empty_slices + cov.legitimate_empty_slices + cov.partial_page1_valid_slices;
  const fullValidCount = cov.complete_non_empty_slices + cov.legitimate_empty_slices;
  const alias = trust.duplicate_aliases[0];
  const partial = trust.partial_page2_3_failures[0];
  const empty = trust.legitimate_empty_slices[0];

  const handleDownloadJson = () => {
    setDownloadBounce((n) => n + 1);
    const blob = new Blob([JSON.stringify(trust, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `peakfuel-trust-audit-${trust.dimensions.day_range[1] ?? "report"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/25 backdrop-blur-md p-2.5 sm:p-6 flex items-start justify-center">
      <div className="w-full max-w-[880px] bg-surface-card rounded-[22px] sm:rounded-sheet shadow-sheet border border-black/[0.06] p-4 sm:p-7 space-y-4 sm:space-y-5 my-2 sm:my-4 sf-appear">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 sm:gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-[20px] sm:text-[26px] font-semibold tracking-tight text-text-primary">
                Data Trust &amp; Coverage Gate
              </h2>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-system-green/15 text-secondary text-[12px] font-semibold">
                <span className="w-1.5 h-1.5 rounded-full bg-system-green" />
                {trust.trust_status === "trusted_with_caveats"
                  ? "Verified with Explicit Caveats"
                  : trust.trust_status}
              </span>
            </div>
            <p className="text-[13px] text-text-secondary">{trust.summary_headline}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close trust modal"
            className="w-9 h-9 rounded-full bg-surface-container hover:bg-surface-container-high flex items-center justify-center text-text-secondary hover:text-text-primary transition-colors shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Rings */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-surface-container-low rounded-2xl p-5 flex items-center gap-5">
            <RingGauge pct={cov.top8_coverage_pct} label="Top-8" colorClass="text-system-green" />
            <div className="min-w-0 tnum">
              <div className="text-[16px] font-semibold text-text-primary">
                First Screen (Top-8)
              </div>
              <div className="text-[14px] font-semibold text-text-primary mt-0.5">
                {top8ValidCount.toLocaleString()} / {cov.dedup_slices_total.toLocaleString()}{" "}
                <span className="text-[12px] font-normal text-text-secondary">
                  dedup slices valid
                </span>
              </div>
              <p className="text-[12px] text-secondary font-medium mt-1.5 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                Zero unmeasured primary shelf slots
              </p>
            </div>
          </div>

          <div className="bg-surface-container-low rounded-2xl p-5 flex items-center gap-5">
            <RingGauge
              pct={cov.full_serp_coverage_pct}
              label="Full SERP"
              colorClass="text-system-orange"
            />
            <div className="min-w-0 tnum">
              <div className="text-[16px] font-semibold text-text-primary">
                Full-SERP (Pages 1–3)
              </div>
              <div className="text-[14px] font-semibold text-text-primary mt-0.5">
                {fullValidCount.toLocaleString()} / {cov.dedup_slices_total.toLocaleString()}{" "}
                <span className="text-[12px] font-normal text-text-secondary">active slices</span>
              </div>
              <p className="text-[12px] text-tertiary font-medium mt-1.5">
                {cov.partial_page1_valid_slices} partial slices excluded from deep rank denominators
              </p>
            </div>
          </div>
        </div>

        {/* Audit Detail Cards */}
        <div className="space-y-3">
          {alias && (
            <div className="rounded-2xl bg-surface-card border border-black/[0.06] p-5 space-y-2.5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Store className="w-4 h-4 text-primary" />
                  <h3 className="text-[15px] font-semibold text-text-primary">
                    Duplicate Store Alias Excluded ({alias.alias_store_id} {alias.alias_name})
                  </h3>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-primary-fixed text-primary text-[11px] font-semibold">
                  DEDUPLICATED
                </span>
              </div>
              <p className="text-[13px] text-text-secondary leading-relaxed">
                {alias.alias_store_id} ({alias.alias_name}) shares{" "}
                {alias.identical_coords ? "identical coordinates and " : ""}
                <strong className="text-text-primary tnum">
                  {alias.matching_serp_rows.toLocaleString()}
                </strong>{" "}
                identical SERP rows with {alias.canonical_store_id} ({alias.canonical_name}).{" "}
                {alias.action}.
              </p>
              <div className="flex flex-wrap items-center gap-2 text-[11px] tnum">
                {alias.signature_sha256 && (
                  <span className="px-2.5 py-1 rounded-lg bg-surface-container font-mono text-text-primary break-all max-w-full">
                    SHA-256: {alias.signature_sha256}
                  </span>
                )}
                <span className="px-2.5 py-1 rounded-lg bg-surface-container text-text-secondary">
                  Rows isolated: <strong className="text-text-primary">{alias.matching_serp_rows.toLocaleString()}</strong>
                </span>
              </div>
            </div>
          )}

          {partial && (
            <div className="rounded-2xl bg-surface-card border border-black/[0.06] p-5 space-y-2.5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CloudOff className="w-4 h-4 text-system-orange" />
                  <h3 className="text-[15px] font-semibold text-text-primary">
                    Partial 502 Upstream Outage ({partial.day})
                  </h3>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-system-orange/15 text-tertiary text-[11px] font-semibold">
                  PAGES 2–3 EXCLUDED
                </span>
              </div>
              <p className="text-[13px] text-text-secondary leading-relaxed">
                {partial.slice_count} slices across {partial.stores.length} stores returned{" "}
                <code>{partial.error}</code> on Pages 2–3 across {partial.keywords_count} keywords.{" "}
                {partial.note}
              </p>
              <div className="flex flex-wrap gap-1.5 pt-0.5 tnum">
                {(partial.store_details ?? partial.stores.map((s) => ({ store_id: s, store_name: s, slice_count: partial.keywords_count }))).map(
                  (sd) => (
                    <span
                      key={sd.store_id}
                      className="px-2.5 py-1 rounded-full bg-surface-container text-[11px] font-medium text-text-primary"
                    >
                      {sd.store_id} {sd.store_name} ({sd.slice_count})
                    </span>
                  )
                )}
              </div>
            </div>
          )}

          {empty && (
            <div className="rounded-2xl bg-surface-card border border-black/[0.06] p-5 space-y-2 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Search className="w-4 h-4 text-text-secondary" />
                  <h3 className="text-[15px] font-semibold text-text-primary">
                    Legitimate Empty Search Results (total = 0)
                  </h3>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-black/[0.06] text-text-secondary text-[11px] font-semibold">
                  ZERO CONFIRMED (NON-ERROR)
                </span>
              </div>
              <p className="text-[13px] text-text-secondary leading-relaxed">
                <strong className="text-text-primary tnum">{empty.slice_count}</strong> slices for{" "}
                <strong>&ldquo;{empty.keyword}&rdquo;</strong> in {empty.city} ({empty.stores.join(", ")})
                validly returned <code>total: 0</code>. {empty.note}
              </p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-black/[0.06]">
          <span className="text-[12px] text-text-tertiary tnum">
            {cov.raw_slices_total.toLocaleString()} raw slices ·{" "}
            {cov.dedup_slices_total.toLocaleString()} deduplicated · {trust.dimensions.active_dedup_stores_count} active stores
          </span>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleDownloadJson}
              className="px-4 py-2 rounded-full bg-black/[0.05] hover:bg-black/10 text-[12px] font-semibold text-text-primary transition-colors flex items-center gap-1.5"
            >
              <BounceSymbol trigger={downloadBounce}>
                <Download className="w-3.5 h-3.5" />
              </BounceSymbol>
              <span>Download Audit JSON</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="px-5 py-2 rounded-full bg-system-blue hover:bg-primary text-white text-[12px] font-semibold shadow-sm transition-colors"
            >
              Done
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
