"use client";

import React from "react";

/** Bespoke Apple-style squircle Peakfuel brand mark (inline SVG, crisp at any DPI). */
export function PeakfuelMonogram({ className = "w-10 h-10" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 44 44"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="Peakfuel Monogram"
    >
      <defs>
        <linearGradient id="pf-squircle" x1="4" y1="2" x2="40" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1D1D1F" />
          <stop offset="55%" stopColor="#111827" />
          <stop offset="100%" stopColor="#0A3A75" />
        </linearGradient>
        <linearGradient id="pf-peak-accent" x1="12" y1="10" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#60A5FA" />
          <stop offset="100%" stopColor="#007AFF" />
        </linearGradient>
        <linearGradient id="pf-rim" x1="22" y1="0" x2="22" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="rgba(255,255,255,0.28)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0.04)" />
        </linearGradient>
      </defs>
      {/* Squircle Base */}
      <rect x="1" y="1" width="42" height="42" rx="12" fill="url(#pf-squircle)" />
      <rect x="1.5" y="1.5" width="41" height="41" rx="11.5" stroke="url(#pf-rim)" strokeWidth="1" />
      {/* Secondary Horizon Peak (Precision Blue) */}
      <path
        d="M21.8 29.5L27.9 18.7C28.4 17.8 29.7 17.8 30.2 18.7L34.2 26.1C34.7 27.1 34 28.3 32.9 28.3H26.4L24.9 29.5H21.8Z"
        fill="url(#pf-peak-accent)"
      />
      {/* Primary Peak + Fuel Bolt Cutout */}
      <path
        d="M10.4 29.5L18.4 13.6C19.1 12.2 21.1 12.2 21.8 13.6L26.8 23.7L23.5 29.5H10.4Z"
        fill="#FFFFFF"
      />
      {/* Dynamic Energy Notch */}
      <path
        d="M19.9 18.2L17.1 23.6H20.1L18.7 27.7L23.1 22.1H19.9L21.1 18.2H19.9Z"
        fill="#007AFF"
      />
    </svg>
  );
}

/**
 * WWDC23 `.symbolEffect(.variableColor.iterative.reversing, isActive: ...)`
 * Three radiating signal arcs whose opacity cycles iteratively when live/active.
 */
export function VariableSignalSymbol({
  isActive = true,
  className = "w-4 h-4 text-system-green",
}: {
  isActive?: boolean;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      className={`sf-variable-color ${className}`}
      data-active={isActive ? "true" : "false"}
      aria-hidden="true"
    >
      <circle cx="12" cy="18" r="1.5" fill="currentColor" className="sf-layer-1" />
      <path d="M8.5 14.5a5 5 0 0 1 7 0" className="sf-layer-2" />
      <path d="M5.5 11.5a9.2 9.2 0 0 1 13 0" className="sf-layer-3" />
    </svg>
  );
}

/**
 * WWDC23 `.symbolEffect(.bounce, options: .repeat(2), value: trigger)`
 * Re-mounts animation cleanly on trigger increment.
 */
export function BounceSymbol({
  trigger,
  children,
  className = "inline-flex items-center justify-center",
}: {
  trigger: number;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span key={trigger} className={`${trigger > 0 ? "sf-bounce" : ""} ${className}`}>
      {children}
    </span>
  );
}

/**
 * WWDC23 `.contentTransition(.symbolEffect(.replace.offUp))`
 * Animates symbol/content replacement smoothly upward when transitionKey changes.
 */
export function ReplaceSymbol({
  transitionKey,
  children,
  className = "inline-flex items-center justify-center",
}: {
  transitionKey: string | number;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span key={transitionKey} className={`sf-replace-off-up ${className}`}>
      {children}
    </span>
  );
}

/** WWDC23 `.symbolEffect(.scale.up, isActive: ...)` indicator dot. */
export function PulseStatusDot({
  active = true,
  colorClass = "bg-system-green",
}: {
  active?: boolean;
  colorClass?: string;
}) {
  return (
    <span
      className={`w-2 h-2 rounded-full shrink-0 sf-scale-up-active ${colorClass}`}
      data-active={active ? "true" : "false"}
    />
  );
}
