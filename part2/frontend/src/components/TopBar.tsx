"use client";

import React, { useLayoutEffect, useRef, useState } from "react";
import { ChevronRight } from "lucide-react";
import type { CityFilter, TrustReport } from "@/lib/types";
import { PeakfuelMonogram, TrustShieldSymbol } from "./SymbolEffects";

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
  trust: TrustReport | null;
  isLoading: boolean;
  onOpenTrust: () => void;
}

export function TopBar({
  city,
  onCityChange,
  trust,
  isLoading,
  onOpenTrust,
}: TopBarProps) {
  const top8Pct = trust?.coverage.top8_coverage_pct ?? 100;
  const fullPct = trust?.coverage.full_serp_coverage_pct ?? 97.02;
  const excludedIds = trust?.excluded_store_ids ?? [];
  const excludedCount = excludedIds.length;

  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [pillStyle, setPillStyle] = useState<{ left: number; width: number; ready: boolean }>({
    left: 0,
    width: 0,
    ready: false,
  });

  useLayoutEffect(() => {
    const updatePill = () => {
      const btn = btnRefs.current[city];
      if (!btn) return;
      setPillStyle({ left: btn.offsetLeft, width: btn.offsetWidth, ready: true });
    };
    updatePill();
    window.addEventListener("resize", updatePill);
    return () => window.removeEventListener("resize", updatePill);
  }, [city]);

  return (
    <div className="fixed top-2.5 sm:top-3 left-2.5 right-2.5 sm:left-6 sm:right-6 z-40 pointer-events-none">
      <header className="pointer-events-auto w-full max-w-[1360px] mx-auto px-3 py-2.5 md:py-0 md:h-14 sm:px-4 rounded-[18px] bg-white/85 backdrop-blur-2xl border border-black/[0.08] shadow-[0_8px_28px_rgba(17,24,39,0.07),0_1px_2px_rgba(17,24,39,0.04)] flex flex-col md:grid md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-stretch md:items-center justify-between gap-2 md:gap-3">
        {/* Top Row on Mobile (Brand + Trust), Split via md:contents on Desktop */}
        <div className="flex items-center justify-between gap-2 min-w-0 md:contents">
          {/* Clean Minimal Brand Lockup */}
          <div className="group flex items-center gap-2.5 min-w-0 cursor-default md:justify-self-start">
            <PeakfuelMonogram className="w-8 h-8 sm:w-9 sm:h-9 shrink-0 shadow-[0_3px_12px_rgba(0,122,255,0.22)] group-hover:scale-[1.04] transition-transform duration-200 rounded-[10px]" />
            <div className="flex flex-col min-w-0">
              <span className="text-[14px] sm:text-[15px] font-bold tracking-[-0.02em] text-text-primary leading-none">
                Peakfuel
              </span>
              <span className="mt-1 text-[10px] sm:text-[11px] font-medium text-text-tertiary leading-none">
                QuickShelf
              </span>
            </div>
          </div>

          {/* Data Trust Pill (with Animated Trust Shield) */}
          <button
            type="button"
            onClick={onOpenTrust}
            className="flex items-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 rounded-full bg-black/[0.03] border border-black/[0.06] hover:bg-black/[0.055] transition-all text-text-primary shrink-0 md:order-3 md:justify-self-end whitespace-nowrap"
          >
            <TrustShieldSymbol
              degraded={trust?.trust_status === "degraded"}
              isLoading={isLoading}
              className="w-4 h-4 shrink-0"
            />
            <span className="text-[12px] font-medium hidden xl:inline tnum">
              {trust ? (
                <>
                  {top8Pct.toFixed(0)}% Top-8 Valid · {fullPct.toFixed(1)}% Full SERP ·{" "}
                  {excludedCount > 0 ? `${excludedIds.join(", ")} Excluded` : "Clean"}
                </>
              ) : (
                "Checking coverage..."
              )}
            </span>
            <span className="text-[11px] sm:text-[12px] font-medium xl:hidden tnum">
              {trust ? `Trust ${fullPct.toFixed(1)}%` : "Checking..."}
            </span>
            <ChevronRight className="w-3.5 h-3.5 text-text-secondary" />
          </button>
        </div>

        {/* Animated Sliding City Control */}
        <nav
          aria-label="City filter"
          className="relative grid grid-cols-3 md:flex items-center bg-black/[0.055] border border-black/[0.04] p-1 rounded-full w-full md:w-auto shrink-0 md:order-2 md:justify-self-center"
        >
          {pillStyle.ready && (
            <span
              aria-hidden="true"
              style={{
                width: `${pillStyle.width}px`,
                transform: `translateX(${pillStyle.left - 4}px)`,
              }}
              className="hidden md:block absolute top-1 bottom-1 left-1 rounded-full bg-white shadow-[0_2px_8px_rgba(17,24,39,0.09)] transition-[transform,width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] pointer-events-none"
            />
          )}
          {CITIES.map((option) => {
            const active = city === option;
            return (
              <button
                key={option}
                ref={(el) => {
                  btnRefs.current[option] = el;
                }}
                type="button"
                onClick={() => onCityChange(option)}
                className={`relative z-10 px-2.5 md:px-3.5 py-1 rounded-full text-[12px] font-semibold text-center whitespace-nowrap transition-colors duration-200 ${
                  active
                    ? pillStyle.ready
                      ? "bg-white md:bg-transparent shadow-pill md:shadow-none text-text-primary"
                      : "bg-white text-text-primary shadow-pill"
                    : "text-text-secondary hover:text-text-primary"
                }`}
              >
                {option}
              </button>
            );
          })}
        </nav>
      </header>
    </div>
  );
}
