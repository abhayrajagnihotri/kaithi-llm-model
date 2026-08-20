"use client";

import Link from "next/link";
import { Sparkles } from "lucide-react";

import { ThemeToggle } from "@/components/theme/ThemeToggle";

interface NavbarProps {
  subtitle?: string;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  maxWidth?: "4xl" | "6xl";
}

export function Navbar({
  subtitle,
  badge,
  actions,
  maxWidth = "6xl",
}: NavbarProps) {
  const maxWidthClass = maxWidth === "4xl" ? "max-w-4xl" : "max-w-6xl";

  return (
    <header className="sticky top-0 z-50 border-b border-slate-200/60 glass-nav dark:border-slate-800/60">
      <div
        className={`mx-auto flex ${maxWidthClass} items-center justify-between gap-4 px-4 py-4 sm:px-6`}
      >
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Link
            href="/"
            className="group flex shrink-0 items-center gap-2 text-lg font-semibold text-slate-900 transition dark:text-white"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-md shadow-indigo-500/30 transition group-hover:shadow-lg group-hover:shadow-indigo-500/40">
              <Sparkles className="h-4 w-4" />
            </span>
            <span>
              Kaithi<span className="gradient-text">AI</span>
            </span>
          </Link>
          {badge}
          {subtitle ? (
            <span className="hidden truncate text-sm text-slate-500 sm:inline dark:text-slate-400">
              {subtitle}
            </span>
          ) : null}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {actions}
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
