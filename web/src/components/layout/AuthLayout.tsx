import { AnimatedBackground } from "@/components/ui/AnimatedBackground";
import { KaithiHeroPanel } from "@/components/ui/KaithiHeroPanel";
import { Navbar } from "@/components/layout/Navbar";

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer: React.ReactNode;
}

export function AuthLayout({ title, subtitle, children, footer }: AuthLayoutProps) {
  return (
    <div className="relative flex min-h-full flex-col">
      <AnimatedBackground variant="auth" />
      <Navbar subtitle="Kaithi → Hindi Platform" />

      <main className="flex flex-1 items-center justify-center px-4 py-12 sm:px-6">
        <div className="grid w-full max-w-5xl items-center gap-10 lg:grid-cols-2 lg:gap-16">
          <div className="hidden animate-fade-in-up lg:block">
            <KaithiHeroPanel />
          </div>

          <div className="w-full max-w-md justify-self-center lg:max-w-none">
            <div className="mb-8 text-center lg:text-left animate-fade-in-up stagger-1">
              <p className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-indigo-100 px-3 py-1 text-xs font-medium text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                <span className="h-1.5 w-1.5 rounded-full bg-indigo-500 animate-pulse-glow" />
                Secure access
              </p>
              <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
                {title}
              </h1>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">{subtitle}</p>
            </div>

            <div className="glass-card rounded-2xl p-6 shadow-2xl shadow-indigo-500/10 sm:p-8 animate-fade-in-up stagger-2">
              {children}
            </div>

            <div className="mt-6 text-center text-sm text-slate-600 dark:text-slate-400 animate-fade-in stagger-3">
              {footer}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
