"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  X,
} from "lucide-react";
import type { AskResponse } from "@/lib/types";
import { AskChatSymbol, BounceSymbol, GroundedChipSymbol, ReplaceSymbol } from "./SymbolEffects";

export interface AskThreadItem {
  id: string;
  question: string;
  loading: boolean;
  response?: AskResponse;
  error?: string;
  errorStatus?: number;
}

interface AskDrawerProps {
  open: boolean;
  onClose: () => void;
  thread: AskThreadItem[];
  onSubmitQuestion: (q: string) => void;
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[\s\S]+?\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-text-primary">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-system-blue/10 text-system-blue font-mono text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function FormattedAnswer({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (keyPrefix: string) => {
    if (!listItems.length) return;
    blocks.push(
      <ul key={keyPrefix} className="space-y-1.5 pl-4 list-disc text-[13.5px] text-text-primary">
        {listItems.map((li, i) => (
          <li key={i} className="leading-relaxed">
            {renderInlineMarkdown(li)}
          </li>
        ))}
      </ul>
    );
    listItems = [];
  };

  lines.forEach((raw, idx) => {
    const line = raw.trim();
    if (!line) {
      flushList(`list-${idx}`);
      return;
    }
    const bulletMatch = line.match(/^(?:[-*•]|\d+\.)\s+(.*)$/);
    if (bulletMatch) {
      listItems.push(bulletMatch[1]);
      return;
    }
    flushList(`list-${idx}`);
    const headingMatch = line.match(/^#{1,4}\s+(.*)$/);
    if (headingMatch) {
      blocks.push(
        <h4 key={`h-${idx}`} className="text-[13px] font-bold uppercase tracking-wide text-text-secondary pt-1">
          {renderInlineMarkdown(headingMatch[1])}
        </h4>
      );
      return;
    }
    blocks.push(
      <p key={`p-${idx}`} className="text-[14px] text-text-primary leading-relaxed">
        {renderInlineMarkdown(line)}
      </p>
    );
  });
  flushList("list-end");

  return <div className="space-y-2.5">{blocks}</div>;
}

export function AskDrawer({ open, onClose, thread, onSubmitQuestion }: AskDrawerProps) {
  const [followUp, setFollowUp] = useState("");
  const [openTraceIds, setOpenTraceIds] = useState<Record<string, boolean>>({});
  const [openPreviewKey, setOpenPreviewKey] = useState<Record<string, boolean>>({});
  const [sendBounce, setSendBounce] = useState(0);

  if (!open) return null;

  const latestModel =
    [...thread].reverse().find((t) => t.response?.model)?.response?.model ?? "Gemini Tool-Grounded";

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    const q = followUp.trim();
    if (!q) return;
    setSendBounce((n) => n + 1);
    setFollowUp("");
    onSubmitQuestion(q);
  };

  return (
    <div className="fixed inset-0 top-0 md:top-[74px] z-50 flex justify-end p-2 sm:p-3">
      <button
        type="button"
        aria-label="Close Ask Peakfuel drawer"
        onClick={onClose}
        className="fixed inset-0 top-0 md:top-[74px] bg-black/20 backdrop-blur-[2px]"
      />
      <aside className="relative z-10 w-full sm:w-[540px] max-w-full h-full bg-surface-card/95 backdrop-blur-2xl rounded-[22px] sm:rounded-sheet overflow-hidden shadow-sheet border border-black/[0.08] flex flex-col sf-drawer-appear">
        {/* Header */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 flex items-center justify-between border-b border-black/[0.06] bg-surface-frosted">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-full bg-system-blue/10 text-system-blue flex items-center justify-center shrink-0">
              <AskChatSymbol active={thread.some((t) => t.loading)} className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h2 className="text-[16px] font-semibold text-text-primary leading-tight">
                Ask Peakfuel Data
              </h2>
              <div className="mt-1 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-system-blue/10 text-system-blue text-[11px] font-semibold">
                <GroundedChipSymbol
                  isActive={thread.some((t) => t.loading)}
                  className="w-3.5 h-3.5 text-system-blue"
                />
                <span className="truncate">{latestModel} · Read-Only Grounded</span>
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Ask-Box"
            className="w-8 h-8 rounded-full bg-black/[0.05] hover:bg-black/10 flex items-center justify-center text-text-secondary hover:text-text-primary transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Thread */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 sm:py-5 space-y-5 sm:space-y-6">
          {thread.length === 0 && (
            <div className="rounded-nested bg-surface-container-low p-5 text-[13px] text-text-secondary">
              Ask any plain-English question about Peakfuel&apos;s QuickShelf rankings, OOS alerts,
              competitors, or data trust caveats.
            </div>
          )}

          {thread.map((item) => {
            const traceExpanded = openTraceIds[item.id] ?? true;
            return (
              <div key={item.id} className="space-y-3">
                {/* User Query */}
                <div className="flex justify-end">
                  <div className="bg-system-blue text-white px-4 py-2.5 rounded-2xl rounded-tr-sm text-[14px] font-medium shadow-sm max-w-[85%]">
                    {item.question}
                  </div>
                </div>

                {/* Loading */}
                {item.loading && (
                  <div className="rounded-2xl bg-surface-container-low p-4 flex items-center gap-3 text-[13px] text-text-secondary">
                    <GroundedChipSymbol isActive={true} className="w-4 h-4 text-system-blue" />
                    <span>Running deterministic analytics &amp; trust tools...</span>
                  </div>
                )}

                {/* Error (e.g., 503 missing GEMINI_API_KEY) */}
                {item.error && (
                  <div className="rounded-2xl bg-system-orange/10 border border-system-orange/25 p-4 space-y-2 text-[13px]">
                    <div className="flex items-center gap-2 font-semibold text-tertiary">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      <span>
                        {item.errorStatus === 503
                          ? "Gemini API Key Required for Live Answers"
                          : "Ask-Box Request Failed"}
                      </span>
                    </div>
                    <p className="text-text-primary leading-relaxed">{item.error}</p>
                    {item.errorStatus === 503 && (
                      <p className="text-[12px] text-text-secondary">
                        Set <code className="px-1.5 py-0.5 bg-white rounded">GEMINI_API_KEY</code> in
                        your environment or <code className="px-1.5 py-0.5 bg-white rounded">.env</code>{" "}
                        and restart the FastAPI backend.
                      </p>
                    )}
                  </div>
                )}

                {/* Grounded Answer + Trace */}
                {item.response && (
                  <div className="space-y-3">
                    <div className="rounded-2xl bg-surface-container-low p-5 space-y-3.5 shadow-sm">
                      <FormattedAnswer text={item.response.answer} />

                      {item.response.trust_warnings.length > 0 && (
                        <div className="rounded-xl bg-system-orange/10 border border-system-orange/20 p-3 space-y-1">
                          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-tertiary uppercase tracking-wide">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            <span>Trust Filter Active</span>
                          </div>
                          <ul className="text-[12px] text-text-secondary space-y-1 list-disc pl-4">
                            {item.response.trust_warnings.map((w, idx) => (
                              <li key={idx}>{w}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>

                    {/* Verified Proof & Tool Trace Accordion */}
                    <div className="rounded-2xl border border-black/[0.06] bg-surface-card overflow-hidden">
                      <button
                        type="button"
                        onClick={() =>
                          setOpenTraceIds((prev) => ({ ...prev, [item.id]: !traceExpanded }))
                        }
                        className="w-full px-3.5 sm:px-4 py-3 flex items-center justify-between gap-2 text-left hover:bg-black/[0.02] transition-colors"
                      >
                        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 min-w-0">
                          <CheckCircle2 className="w-4 h-4 text-system-green shrink-0" />
                          <span className="text-[12px] font-semibold text-text-primary tnum">
                            Verified Proof &amp; Tool Trace ·{" "}
                            {item.response.grounding_check.tools_executed} tool(s)
                          </span>
                          <span className="px-2 py-0.5 rounded-full bg-system-green/10 text-secondary text-[11px] font-semibold tnum">
                            {item.response.grounding_check.matched_numbers.length}/
                            {item.response.grounding_check.cited_numbers_checked} nums matched
                          </span>
                        </div>
                        <ReplaceSymbol transitionKey={traceExpanded ? "up" : "down"}>
                          {traceExpanded ? (
                            <ChevronUp className="w-4 h-4 text-text-secondary" />
                          ) : (
                            <ChevronDown className="w-4 h-4 text-text-secondary" />
                          )}
                        </ReplaceSymbol>
                      </button>

                      {traceExpanded && (
                        <div className="px-4 pb-4 pt-1 space-y-2.5 border-t border-black/[0.05]">
                          {item.response.evidence.map((ev, idx) => {
                            const pKey = `${item.id}-${idx}`;
                            const showRaw = openPreviewKey[pKey] ?? false;
                            return (
                              <div
                                key={pKey}
                                className="rounded-xl bg-canvas-background p-3 space-y-1.5"
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <div className="flex items-center gap-2 min-w-0">
                                    <span className="w-5 h-5 rounded-full bg-system-blue/10 text-system-blue text-[11px] font-bold flex items-center justify-center shrink-0 tnum">
                                      {idx + 1}
                                    </span>
                                    <code className="text-[12px] font-semibold text-text-primary truncate">
                                      {ev.tool}({JSON.stringify(ev.args)})
                                    </code>
                                  </div>
                                  <span className="text-[11px] font-medium text-text-tertiary shrink-0 tnum">
                                    {ev.duration_ms.toFixed(1)} ms
                                  </span>
                                </div>
                                <div className="flex items-center justify-between gap-2 text-[12px] text-text-secondary">
                                  <span className="flex items-center gap-1.5">
                                    <Database className="w-3 h-3 text-text-tertiary shrink-0" />
                                    {ev.summary}
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setOpenPreviewKey((prev) => ({
                                        ...prev,
                                        [pKey]: !showRaw,
                                      }))
                                    }
                                    className="text-[11px] font-semibold text-system-blue hover:underline shrink-0"
                                  >
                                    {showRaw ? "Hide payload" : "Raw payload"}
                                  </button>
                                </div>
                                {showRaw && (
                                  <pre className="mt-1 p-2.5 rounded-lg bg-white border border-black/[0.06] text-[11px] font-mono text-text-secondary overflow-x-auto max-h-48">
                                    {ev.output_preview}
                                  </pre>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Follow-up Input */}
        <form
          onSubmit={handleSend}
          className="px-5 py-3.5 border-t border-black/[0.06] bg-surface-frosted flex items-center gap-2.5"
        >
          <input
            type="text"
            value={followUp}
            onChange={(e) => setFollowUp(e.target.value)}
            placeholder="Ask a follow-up question..."
            className="flex-1 px-4 py-2 rounded-full bg-black/[0.04] border border-black/[0.06] text-[13px] text-text-primary placeholder:text-text-tertiary focus:outline-none focus:ring-2 focus:ring-system-blue/40"
          />
          <button
            type="submit"
            aria-label="Send follow-up question"
            className="w-9 h-9 rounded-full bg-system-blue hover:bg-primary text-white flex items-center justify-center shadow-sm transition-colors shrink-0"
          >
            <BounceSymbol trigger={sendBounce}>
              <ArrowUp className="w-4 h-4" />
            </BounceSymbol>
          </button>
        </form>
      </aside>
    </div>
  );
}
