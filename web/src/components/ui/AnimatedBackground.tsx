import { cn } from "@/lib/utils";

interface AnimatedBackgroundProps {
  variant?: "hero" | "subtle" | "auth";
  className?: string;
}

export function AnimatedBackground({
  variant = "subtle",
  className,
}: AnimatedBackgroundProps) {
  const isHero = variant === "hero";
  const isAuth = variant === "auth";

  return (
    <div
      aria-hidden
      className={cn("pointer-events-none fixed inset-0 -z-10 overflow-hidden", className)}
    >
      <div
        className={cn(
          "absolute inset-0 animate-gradient",
          isHero
            ? "bg-gradient-to-br from-indigo-50 via-white to-violet-100 dark:from-slate-950 dark:via-indigo-950/40 dark:to-violet-950/30"
            : isAuth
              ? "bg-gradient-to-br from-slate-50 via-indigo-50/50 to-violet-50 dark:from-slate-950 dark:via-indigo-950/30 dark:to-slate-900"
              : "bg-gradient-to-br from-slate-50 via-white to-indigo-50/60 dark:from-slate-950 dark:via-slate-900 dark:to-indigo-950/20",
        )}
      />

      <div
        className={cn(
          "absolute -left-32 -top-32 rounded-full blur-3xl animate-pulse-glow",
          isHero ? "h-[500px] w-[500px] bg-indigo-400/30" : "h-72 w-72 bg-indigo-400/20 dark:bg-indigo-500/10",
        )}
      />
      <div
        className={cn(
          "absolute -right-24 top-1/4 rounded-full blur-3xl animate-float-slow",
          isHero ? "h-[400px] w-[400px] bg-violet-400/25" : "h-64 w-64 bg-violet-400/15 dark:bg-violet-500/10",
        )}
      />
      <div
        className={cn(
          "absolute bottom-0 left-1/3 rounded-full blur-3xl animate-pulse-glow",
          isHero ? "h-80 w-80 bg-cyan-400/20" : "h-56 w-56 bg-cyan-400/10 dark:bg-cyan-500/5",
        )}
        style={{ animationDelay: "2s" }}
      />

      <div
        className="absolute inset-0 opacity-[0.35] dark:opacity-[0.15]"
        style={{
          backgroundImage: `radial-gradient(circle at 1px 1px, rgb(99 102 241 / 0.15) 1px, transparent 0)`,
          backgroundSize: "32px 32px",
        }}
      />

      {isHero ? (
        <>
          <span
            className="animate-script-float absolute left-[8%] top-[20%] text-5xl text-indigo-600/20 dark:text-indigo-400/15"
            style={{ animationDelay: "0s" }}
          >
            𑂢𑂹𑂩𑂰
          </span>
          <span
            className="animate-script-float absolute right-[12%] top-[30%] text-4xl text-violet-600/20 dark:text-violet-400/15"
            style={{ animationDelay: "1.5s" }}
          >
            𑂍𑂰𑂨𑂹
          </span>
          <span
            className="animate-script-float absolute bottom-[25%] left-[15%] text-3xl text-cyan-600/15 dark:text-cyan-400/10"
            style={{ animationDelay: "3s" }}
          >
            𑂔𑂲
          </span>
        </>
      ) : null}
    </div>
  );
}
