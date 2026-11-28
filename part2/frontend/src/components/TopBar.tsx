"use client";

import React from "react";
import { ChevronRight } from "lucide-react";
import type { CityFilter, TrustReport } from "@/lib/types";
import { PeakfuelMonogram, VariableSignalSymbol } from "./SymbolEffects";

const CITIES: CityFilter[] = ["All Cities", "Bengaluru", "Pune"];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatHumanDate(isoDay?: string, withYear = true): string {
  if (!isoDay) return "";
  const [y, m, d] = isoDay.split("-");
  const monthIdx = Number(m) - 1;
  if (!y || Number.isNaN(monthIdx) || monthIdx < 0 || monthIdx > 11) return isoDay;
  return withYear ? `${MONTHS[monthIdx]} ${Number(d)}, ${y}` : `${MONTHS[monthIdx]} ${Number(d)}`;
}

interface TopBarProps {
  city: CityFilter;
  onCityChange: (c: CityFilter) => void;
  latestDay?: string;
  baselineWindow?: [string, string];
  trust: TrustReport | null;
  isLoading: boolean;
  onOpenTrust: () => void;
}

export function TopBar({
  city,
  onCityChange,
  latestDay,
  baselineWindow,
  trust,
  isLoading,
  onOpenTrust,
}: TopBarProps) {
  const top8Pct = trust?.coverage.top8_coverage_pct ?? 100;
  const fullPct = trust?.coverage.full_serp_coverage_pct ?? 97.02;
  const excludedIds = trust?.excluded_store_ids ?? [];
  const excludedCount = excludedIds.length;

  return (
    <header className="fixed top-0 left-0 right-0 z-40 h-16 bg-surface-frosted backdrop-blur-xl border-b border-black/[0.05] shadow-[0_1px_8px_rgba(0,0,0,0.04)]">
      <div className="h-full w-full max-w-[1400px] mx-auto px-4 sm:px-6 flex items-center justify-between gap-3">
        {/* Redesigned Brand Lockup */}
        <div className="group flex items-center gap-3 min-w-0 cursor-default">
          <PeakfuelMonogram className="w-10 h-10 shrink-0 shadow-[0_3px_12px_rgba(0,122,255,0.22)] group-hover:scale-[1.04] transition-transform duration-200 rounded-[12px]" />
          <div className="flex flex-col min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-[16px] font-bold tracking-[-0.02em] text-text-primary leading-none">
                Peakfuel
              </span>
              <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-full bg-black/[0.05] text-[10px] font-semibold uppercase tracking-wider text-text-secondary">
                Morning Brief
              </span>
            </div>
            <div className="flex items-center gap-1.5 mt-1 text-[11px] font-medium text-text-secondary leading-none tnum truncate">
              <span className="text-text-primary/80 font-semibold">QuickShelf</span>
              <span className="text-text-tertiary">·</span>
              <span>{latestDay ? formatHumanDate(latestDay) : "Syncing..."}</span>
              {baselineWindow && (
                <span className="hidden sm:inline text-text-tertiary">
                  · vs {formatHumanDate(baselineWindow[0], false)}–
                  {formatHumanDate(baselineWindow[1], false)}
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Segmented City Control */}
        <nav
          aria-label="City filter"
          className="flex items-center bg-black/[0.05] p-1 rounded-full shrink-0"
        >
          {CITIES.map((option) => {
            const active = city === option;
            return (
              <button
                key={option}
                type="button"
                onClick={() => onCityChange(option)}
                className={`px-3.5 py-1 rounded-full text-[12px] font-semibold transition-all duration-150 ${
                  active
                    ? "bg-surface-card text-text-primary shadow-pill"
                    : "text-text-secondary hover:text-text-primary"
                }`}
              >
                {option}
              </button>
            );
          })}
        </nav>

        {/* Data Trust Pill */}
        <button
          type="button"
          onClick={onOpenTrust}
          className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface-card/90 border border-black/[0.06] shadow-[0_2px_8px_rgba(0,0,0,0.04)] hover:bg-surface-card hover:shadow-pill transition-all text-text-primary shrink-0"
        >
          <VariableSignalSymbol
            isActive={isLoading}
            className={`w-3.5 h-3.5 ${
              trust?.trust_status === "degraded" ? "text-system-red" : "text-system-green"
            }`}
          />
          <span className="text-[12px] font-medium hidden lg:inline tnum">
            {trust ? (
              <>
                {top8Pct.toFixed(0)}% Top-8 Valid · {fullPct.toFixed(1)}% Full SERP ·{" "}
                {excludedCount > 0 ? `${excludedIds.join(", ")} Excluded` : "Clean"}
              </>
            ) : (
              "Checking coverage..."
            )}
          </span>
          <span className="text-[12px] font-medium lg:hidden tnum">
            {trust ? `Trust ${fullPct.toFixed(1)}%` : "Checking..."}
          </span>
          <ChevronRight className="w-3.5 h-3.5 text-text-secondary" />
        </button>
      </div>
    </header>
  );
}
