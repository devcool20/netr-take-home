"use client";

import React from "react";

/**
 * Lordicon-inspired animated Peakfuel + QuickShelf brand emblem (3.6s harmonic pulse/vibration loop).
 * Crisp duotone mountain + electric fuel bolt + Top-8 shelf telemetry ticks inside an obsidian-cobalt squircle.
 */
export function PeakfuelMonogram({ className = "w-10 h-10" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 44 44"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`pf-logo-root select-none ${className}`}
      aria-label="Peakfuel Animated Emblem"
    >
      <defs>
        <clipPath id="pf-squircle-clip">
          <rect x="1" y="1" width="42" height="42" rx="12" />
        </clipPath>
        <linearGradient id="pf-squircle" x1="4" y1="2" x2="40" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1D1D1F" />
          <stop offset="52%" stopColor="#0F172A" />
          <stop offset="100%" stopColor="#0A3A75" />
        </linearGradient>
        <radialGradient id="pf-aura-grad" cx="50%" cy="48%" r="52%">
          <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.45" />
          <stop offset="60%" stopColor="#007AFF" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#007AFF" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="pf-peak-accent" x1="22" y1="16" x2="35" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#7DD3FC" />
          <stop offset="50%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#007AFF" />
        </linearGradient>
        <linearGradient id="pf-peak-main" x1="18" y1="11" x2="21" y2="31" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#DCEBFF" />
        </linearGradient>
        <linearGradient id="pf-bolt-grad" x1="17" y1="16" x2="23" y2="28" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="55%" stopColor="#0A84FF" />
          <stop offset="100%" stopColor="#0055D4" />
        </linearGradient>
        <linearGradient id="pf-sheen-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
          <stop offset="50%" stopColor="#FFFFFF" stopOpacity="0.22" />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="pf-rim" x1="22" y1="0" x2="22" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="rgba(255,255,255,0.34)" />
          <stop offset="50%" stopColor="rgba(125,211,252,0.16)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0.06)" />
        </linearGradient>
      </defs>

      {/* Clipped Squircle Canvas */}
      <g clipPath="url(#pf-squircle-clip)">
        <rect x="1" y="1" width="42" height="42" rx="12" fill="url(#pf-squircle)" />

        {/* Ambient Energy Glow behind Peak */}
        <circle cx="22" cy="22" r="18" fill="url(#pf-aura-grad)" className="pf-logo-aura" />

        {/* QuickShelf Live Slot Telemetry Bars (top-right horizon) */}
        <g className="pf-logo-slots" strokeLinecap="round">
          <rect x="27" y="9" width="8" height="2" rx="1" fill="#38BDF8" className="pf-slot-1" />
          <rect x="30" y="12.5" width="5" height="2" rx="1" fill="#60A5FA" className="pf-slot-2" />
          <circle cx="27.5" cy="13.5" r="1" fill="#34C759" className="pf-slot-dot" />
        </g>

        {/* Secondary Precision Ridge */}
        <path
          d="M21.4 30.2L27.9 18.7C28.4 17.8 29.7 17.8 30.2 18.7L34.7 26.9C35.2 27.9 34.5 29.1 33.4 29.1H26.1L24.5 30.2H21.4Z"
          fill="url(#pf-peak-accent)"
          className="pf-logo-ridge"
        />

        {/* Primary Vibrating Peak + Fuel Bolt */}
        <g className="pf-logo-core">
          <path
            d="M9.6 30.2L18.1 13.1C18.8 11.7 20.8 11.7 21.5 13.1L26.8 23.8L23.4 30.2H9.6Z"
            fill="url(#pf-peak-main)"
          />
          <path
            d="M20.1 17.2L16.9 23.1H20.1L18.6 28.2L23.4 21.8H20.1L21.3 17.2H20.1Z"
            fill="url(#pf-bolt-grad)"
            className="pf-logo-bolt"
          />
        </g>

        {/* QuickShelf Base Rail + Sliding Pulse */}
        <line
          x1="9.5"
          y1="33.5"
          x2="34.5"
          y2="33.5"
          stroke="rgba(255,255,255,0.16)"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <line
          x1="9.5"
          y1="33.5"
          x2="19.5"
          y2="33.5"
          stroke="#38BDF8"
          strokeWidth="1.8"
          strokeLinecap="round"
          className="pf-logo-rail-pulse"
        />

        {/* Summit Fuel Spark */}
        <path
          d="M19.8 6.8L20.4 8.4L22 9L20.4 9.6L19.8 11.2L19.2 9.6L17.6 9L19.2 8.4L19.8 6.8Z"
          fill="#7DD3FC"
          className="pf-logo-spark"
        />

        {/* Diagonal Specular Glass Sweep */}
        <polygon
          points="-18,0 -6,0 14,44 2,44"
          fill="url(#pf-sheen-grad)"
          className="pf-logo-sheen"
        />
      </g>

      {/* Precision Inner Glass Rim */}
      <rect x="1.5" y="1.5" width="41" height="41" rx="11.5" stroke="url(#pf-rim)" strokeWidth="1" />
    </svg>
  );
}

/**
 * Lordicon-inspired animated Trust Shield emblem (replaces Wi-Fi icon on Trust pill).
 * Perimeter shield with an animated verification checkmark pulse (or alert pulse when degraded).
 */
export function TrustShieldSymbol({
  degraded = false,
  isLoading = false,
  className = "w-4 h-4",
}: {
  degraded?: boolean;
  isLoading?: boolean;
  className?: string;
}) {
  const colorClass = degraded ? "text-system-red" : "text-system-green";
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`pf-shield-root ${colorClass} ${className}`}
      data-loading={isLoading ? "true" : "false"}
      aria-hidden="true"
    >
      <path
        d="M12 2.8L5.2 5.4V11.2C5.2 15.65 8.15 19.65 12 21.1C15.85 19.65 18.8 15.65 18.8 11.2V5.4L12 2.8Z"
        fill="currentColor"
        fillOpacity="0.14"
        stroke="currentColor"
        strokeWidth={1.75}
        strokeLinejoin="round"
        className="pf-shield-frame"
      />
      {degraded ? (
        <path
          d="M12 8.2V12.6M12 15.6H12.01"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          className="pf-shield-mark"
        />
      ) : (
        <path
          d="M8.8 12.1L11.05 14.35L15.45 9.75"
          stroke="currentColor"
          strokeWidth={1.95}
          strokeLinecap="round"
          strokeLinejoin="round"
          className="pf-shield-mark"
        />
      )}
    </svg>
  );
}

/**
 * Lordicon-inspired animated AI Chat Bubble emblem (replaces Sparkles star in Ask-Box).
 * Clean rounded chat bubble with staggered animated pulse dots inside.
 */
export function AskChatSymbol({
  active = false,
  className = "w-4 h-4",
}: {
  active?: boolean;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`pf-chat-root ${className}`}
      data-active={active ? "true" : "false"}
      aria-hidden="true"
    >
      <path
        d="M4.5 6.8C4.5 5.25 5.75 4 7.3 4H16.7C18.25 4 19.5 5.25 19.5 6.8V13.7C19.5 15.25 18.25 16.5 16.7 16.5H10.6L6.7 19.7C6.15 20.15 5.3 19.75 5.3 19.04V16.4C4.8 16.02 4.5 15.42 4.5 14.75V6.8Z"
        fill="currentColor"
        fillOpacity="0.16"
        stroke="currentColor"
        strokeWidth={1.85}
        strokeLinejoin="round"
        className="pf-chat-bubble"
      />
      <circle cx="8.8" cy="10.25" r="1.15" fill="currentColor" className="pf-chat-dot-1" />
      <circle cx="12" cy="10.25" r="1.15" fill="currentColor" className="pf-chat-dot-2" />
      <circle cx="15.2" cy="10.25" r="1.15" fill="currentColor" className="pf-chat-dot-3" />
    </svg>
  );
}

/**
 * Lordicon-inspired Grounded Compute/Database Chip emblem (replaces Wi-Fi icon next to model badge).
 */
export function GroundedChipSymbol({
  isActive = false,
  className = "w-3.5 h-3.5",
}: {
  isActive?: boolean;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`pf-chip-root ${className}`}
      data-active={isActive ? "true" : "false"}
      aria-hidden="true"
    >
      <path
        d="M9.5 3.5V6M14.5 3.5V6M9.5 18V20.5M14.5 18V20.5M3.5 9.5H6M3.5 14.5H6M18 9.5H20.5M18 14.5H20.5"
        stroke="currentColor"
        strokeWidth={1.8}
        strokeLinecap="round"
        className="pf-chip-pins"
      />
      <rect
        x="6"
        y="6"
        width="12"
        height="12"
        rx="3"
        fill="currentColor"
        fillOpacity="0.14"
        stroke="currentColor"
        strokeWidth={1.8}
      />
      <circle cx="12" cy="12" r="2.2" fill="currentColor" className="pf-chip-core" />
    </svg>
  );
}

/**
 * WWDC23 `.symbolEffect(.variableColor.iterative.reversing, isActive: ...)`
 * Retained for compatibility where needed.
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
