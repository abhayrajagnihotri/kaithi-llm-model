"use client";

import Link from "next/link";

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
    <header className="border-b border-slate-200/80 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80">
      <div
        className={`mx-auto flex ${maxWidthClass} items-center justify-between gap-4 px-4 py-4 sm:px-6`}
      >
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Link
            href="/"
            className="shrink-0 text-lg font-semibold text-slate-900 dark:text-white"
          >
            Kaithi<span className="text-indigo-600 dark:text-indigo-400">AI</span>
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
