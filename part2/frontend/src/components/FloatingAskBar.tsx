"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, HelpCircle, Search, ShieldCheck } from "lucide-react";
import { AskChatSymbol, BounceSymbol } from "./SymbolEffects";

const QUICK_PROMPTS = [
  {
    text: "How did we do on protein bar this week?",
    icon: "search",
    color: "text-system-blue",
  },
  {
    text: "Why did we lose ground in Bengaluru?",
    icon: "help",
    color: "text-system-orange",
  },
  {
    text: "Can we trust November 9 data?",
    icon: "trust",
    color: "text-system-green",
  },
] as const;

interface FloatingAskBarProps {
  onAsk: (question: string) => void;
  disabled?: boolean;
}

export function FloatingAskBar({ onAsk, disabled = false }: FloatingAskBarProps) {
  const [query, setQuery] = useState("");
  const [bounceCount, setBounceCount] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const submitText = (raw: string) => {
    const trimmed = raw.trim();
    if (!trimmed || disabled) return;
    setBounceCount((n) => n + 1);
    setQuery("");
    onAsk(trimmed);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submitText(query);
  };

  return (
    <div className="fixed bottom-3 sm:bottom-4 left-0 right-0 z-30 px-3 sm:px-4 pointer-events-none">
      <div className="max-w-[780px] mx-auto flex flex-col items-center gap-2 pointer-events-auto">
        <div className="w-full flex flex-nowrap sm:flex-wrap items-center justify-start sm:justify-center gap-1.5 sm:gap-2 px-1 overflow-x-auto no-scrollbar">
          {QUICK_PROMPTS.map((chip) => (
            <button
              key={chip.text}
              type="button"
              onClick={() => submitText(chip.text)}
              className="shrink-0 whitespace-nowrap px-3 py-1 rounded-full bg-surface-frosted backdrop-blur-xl border border-black/[0.06] shadow-pill hover:bg-white text-[11px] font-medium text-text-secondary hover:text-text-primary transition-all flex items-center gap-1.5"
            >
              {chip.icon === "search" && <Search className={`w-3 h-3 shrink-0 ${chip.color}`} />}
              {chip.icon === "help" && <HelpCircle className={`w-3 h-3 shrink-0 ${chip.color}`} />}
              {chip.icon === "trust" && <ShieldCheck className={`w-3 h-3 shrink-0 ${chip.color}`} />}
              <span>{chip.text}</span>
            </button>
          ))}
        </div>

        <form
          onSubmit={handleSubmit}
          className="w-full bg-surface-frosted backdrop-blur-2xl border border-black/[0.08] shadow-spotlight rounded-full px-2.5 sm:px-3.5 py-1.5 sm:py-2 flex items-center gap-2.5 sm:gap-3"
        >
          <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-system-blue to-primary flex items-center justify-center shrink-0 shadow-sm text-white">
            <AskChatSymbol className="w-4 h-4" />
          </div>
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask Peakfuel's shelf data, ranks, or stockouts..."
            className="w-full min-w-0 bg-transparent border-0 outline-none text-[13px] sm:text-[14px] text-text-primary placeholder:text-text-tertiary"
          />
          <div className="flex items-center gap-1.5 shrink-0">
            <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded bg-black/[0.05] text-[10px] font-medium text-text-tertiary">
              ⌘K
            </span>
            <button
              type="submit"
              aria-label="Submit question"
              className="w-8 h-8 rounded-full bg-system-blue hover:bg-primary text-white flex items-center justify-center transition-colors shadow-sm"
            >
              <BounceSymbol trigger={bounceCount}>
                <ArrowUp className="w-4 h-4" />
              </BounceSymbol>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
