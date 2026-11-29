"use client";

import React, { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DailyTrendPoint } from "@/lib/types";
import { ReplaceSymbol } from "./SymbolEffects";

type ChartMode = "sov" | "dcg";

interface VisibilityTrendCardProps {
  daily: DailyTrendPoint[];
  baselineOrgPct: number;
  baselineDcg: number;
  latestOrgPct: number;
  latestSponPct: number;
  latestDcg: number;
  onSelectDay?: (day: string) => void;
}

function shortDayLabel(day: string): string {
  const parts = day.split("-");
  if (parts.length !== 3) return day;
  return `Nov ${Number(parts[2])}`;
}

export function VisibilityTrendCard({
  daily,
  baselineOrgPct,
  baselineDcg,
  latestOrgPct,
  latestSponPct,
  latestDcg,
  onSelectDay,
}: VisibilityTrendCardProps) {
  const [mode, setMode] = useState<ChartMode>("sov");

  const chartData = daily.map((d) => ({
    ...d,
    label: shortDayLabel(d.day),
  }));

  const nov9 = chartData.find((d) => d.day === "2026-11-09");
  const partialCount = nov9?.partial_pages_2_3_slices ?? 0;

  return (
    <div className="lg:col-span-7 rounded-bento bg-surface-card p-4 sm:p-6 border border-black/[0.06] shadow-bento flex flex-col justify-between gap-4 sm:gap-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[18px] sm:text-[20px] font-semibold tracking-[-0.02em] text-text-primary">
              14-Day Visibility Trend
            </h2>
            <span className="text-[11px] font-medium text-text-tertiary tnum">
              {daily.length
                ? `${shortDayLabel(daily[0].day)} – ${shortDayLabel(daily[daily.length - 1].day)}`
                : ""}
            </span>
          </div>
          <p className="text-[12px] text-text-secondary mt-0.5">
            {mode === "sov"
              ? "Search-volume-weighted Top-8 SOV (Organic vs Sponsored kept separate)"
              : "Top-8 DCG rank quality inside positions 1–8"}
          </p>
        </div>

        <div className="grid grid-cols-2 sm:flex items-center bg-black/[0.05] p-1 rounded-full w-full sm:w-auto shrink-0">
          <button
            type="button"
            onClick={() => setMode("sov")}
            className={`px-3 py-1 rounded-full text-[12px] font-semibold whitespace-nowrap text-center transition-all ${
              mode === "sov"
                ? "bg-surface-card text-text-primary shadow-pill"
                : "text-text-secondary hover:text-text-primary"
            }`}
          >
            Organic vs Sponsored
          </button>
          <button
            type="button"
            onClick={() => setMode("dcg")}
            className={`px-3 py-1 rounded-full text-[12px] font-semibold whitespace-nowrap text-center transition-all ${
              mode === "dcg"
                ? "bg-surface-card text-text-primary shadow-pill"
                : "text-text-secondary hover:text-text-primary"
            }`}
          >
            Top-8 DCG
          </button>
        </div>
      </div>

      {/* Nov 9 Data Trust Callout */}
      {partialCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 rounded-2xl sm:rounded-full bg-system-orange/10 border border-system-orange/20 text-[11px] font-medium text-tertiary">
          <span className="flex items-start sm:items-center gap-2 tnum">
            <span className="w-2 h-2 rounded-full bg-system-orange shrink-0 mt-1 sm:mt-0" />
            <span>
              <strong>Nov 9:</strong> {partialCount} slices had Pages 2–3 fail (502) · Top-8 (Page 1)
              remains 100% valid
            </span>
          </span>
          {onSelectDay && (
            <button
              type="button"
              onClick={() => onSelectDay("2026-11-09")}
              className="text-system-blue hover:underline font-semibold shrink-0"
            >
              Inspect Nov 9 ›
            </button>
          )}
        </div>
      )}

      <ReplaceSymbol transitionKey={mode} className="block w-full">
        <div className="w-full h-[250px]">
          {chartData.length === 0 ? (
            <div className="w-full h-full rounded-nested bg-surface-container-low flex items-center justify-center text-[13px] text-text-tertiary">
              Loading 14-day telemetry...
            </div>
          ) : mode === "sov" ? (
            <ResponsiveContainer key={`rc-sov-${chartData.length}`} width="100%" height={250}>
              <AreaChart data={chartData} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="orgGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#007AFF" stopOpacity={0.22} />
                    <stop offset="100%" stopColor="#007AFF" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="sponGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#FF9F0A" stopOpacity={0.2} />
                    <stop offset="100%" stopColor="#FF9F0A" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(0,0,0,0.05)" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "#86868B" }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  width={44}
                  tick={{ fontSize: 11, fill: "#86868B" }}
                  axisLine={false}
                  tickLine={false}
                  domain={[0, (max: number) => Math.ceil(Math.max(max, baselineOrgPct) + 4)]}
                  tickFormatter={(v: number) => `${v.toFixed(0)}%`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "rgba(255, 255, 255, 0.92)",
                    backdropFilter: "blur(16px)",
                    border: "1px solid rgba(0, 0, 0, 0.08)",
                    borderRadius: "16px",
                    boxShadow: "0 8px 24px rgba(0, 0, 0, 0.08)",
                    fontSize: "12px",
                  }}
                  formatter={(value: number, name: string) => [`${Number(value).toFixed(2)}%`, name]}
                />
                <ReferenceLine
                  y={baselineOrgPct}
                  stroke="#86868B"
                  strokeDasharray="4 4"
                  label={{
                    value: `W1 Org Base ${baselineOrgPct.toFixed(1)}%`,
                    position: "insideTopRight",
                    fill: "#86868B",
                    fontSize: 10,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="organic_sov_pct"
                  name="Peakfuel Organic SOV"
                  stroke="#007AFF"
                  strokeWidth={2.5}
                  fill="url(#orgGrad)"
                  isAnimationActive={false}
                  dot={{ r: 2.5, fill: "#007AFF", strokeWidth: 0 }}
                  activeDot={{ r: 5 }}
                />
                <Area
                  type="monotone"
                  dataKey="sponsored_sov_pct"
                  name="Peakfuel Sponsored SOV"
                  stroke="#FF9F0A"
                  strokeWidth={2}
                  fill="url(#sponGrad)"
                  isAnimationActive={false}
                  dot={{ r: 2, fill: "#FF9F0A", strokeWidth: 0 }}
                  activeDot={{ r: 4 }}
                />
                {nov9 && (
                  <ReferenceDot
                    x={nov9.label}
                    y={nov9.organic_sov_pct}
                    r={5}
                    fill="#FF9F0A"
                    stroke="#FFFFFF"
                    strokeWidth={2}
                  />
                )}
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <ResponsiveContainer key={`rc-dcg-${chartData.length}`} width="100%" height={250}>
              <AreaChart data={chartData} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="dcgGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#0058BC" stopOpacity={0.22} />
                    <stop offset="100%" stopColor="#0058BC" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(0,0,0,0.05)" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "#86868B" }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  width={44}
                  tick={{ fontSize: 11, fill: "#86868B" }}
                  axisLine={false}
                  tickLine={false}
                  domain={[
                    (min: number) => Number(Math.max(0, min - 0.08).toFixed(2)),
                    (max: number) => Number((Math.max(max, baselineDcg) + 0.08).toFixed(2)),
                  ]}
                  tickFormatter={(v: number) => v.toFixed(2)}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "rgba(255, 255, 255, 0.92)",
                    backdropFilter: "blur(16px)",
                    border: "1px solid rgba(0, 0, 0, 0.08)",
                    borderRadius: "16px",
                    boxShadow: "0 8px 24px rgba(0, 0, 0, 0.08)",
                    fontSize: "12px",
                  }}
                  formatter={(value: number, name: string) => [Number(value).toFixed(4), name]}
                />
                <ReferenceLine
                  y={baselineDcg}
                  stroke="#86868B"
                  strokeDasharray="4 4"
                  label={{
                    value: `W1 DCG Base ${baselineDcg.toFixed(3)}`,
                    position: "insideTopRight",
                    fill: "#86868B",
                    fontSize: 10,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="top8_dcg"
                  name="Top-8 DCG"
                  stroke="#0058BC"
                  strokeWidth={2.5}
                  fill="url(#dcgGrad)"
                  isAnimationActive={false}
                  dot={{ r: 2.5, fill: "#0058BC", strokeWidth: 0 }}
                  activeDot={{ r: 5 }}
                />
                {nov9 && (
                  <ReferenceDot
                    x={nov9.label}
                    y={nov9.top8_dcg}
                    r={5}
                    fill="#FF9F0A"
                    stroke="#FFFFFF"
                    strokeWidth={2}
                  />
                )}
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </ReplaceSymbol>

      <div className="flex flex-wrap items-center justify-between gap-3 bg-canvas-background/80 px-4 py-3 rounded-nested tnum">
        {mode === "sov" ? (
          <div className="flex flex-wrap items-center gap-5">
            <div className="flex items-center gap-2 text-[12px] font-medium text-text-primary">
              <span className="w-3 h-0.5 bg-system-blue rounded-full" />
              Peakfuel Organic ({latestOrgPct.toFixed(2)}%)
            </div>
            <div className="flex items-center gap-2 text-[12px] font-medium text-text-primary">
              <span className="w-3 h-0.5 bg-system-orange rounded-full" />
              Peakfuel Sponsored ({latestSponPct.toFixed(2)}%)
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 text-[12px] font-medium text-text-primary">
            <span className="w-3 h-0.5 bg-primary rounded-full" />
            Latest Top-8 DCG ({latestDcg.toFixed(4)} vs W1 {baselineDcg.toFixed(4)})
          </div>
        )}
        <span className="text-[11px] text-text-secondary">
          Unmeasured Pages 2–3 excluded from full-SERP denominators
        </span>
      </div>
    </div>
  );
}
