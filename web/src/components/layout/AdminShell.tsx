"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { AnimatedBackground } from "@/components/ui/AnimatedBackground";
import { Navbar } from "@/components/layout/Navbar";
import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/admin", label: "Overview", exact: true },
  { href: "/admin/users", label: "Registered Users" },
  { href: "/admin/gpu", label: "GPU" },
  { href: "/admin/datasets", label: "Datasets" },
  { href: "/admin/training", label: "Training" },
  { href: "/admin/evaluation", label: "Evaluation" },
  { href: "/admin/models", label: "Models" },
  { href: "/admin/export", label: "Export" },
];

interface AdminShellProps {
  children: React.ReactNode;
  title?: string;
  description?: string;
}

export function AdminShell({ children, title, description }: AdminShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { logout } = useAuth();

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  return (
    <div className="relative min-h-full">
      <AnimatedBackground variant="subtle" />

      <Navbar
        maxWidth="6xl"
        badge={
          <span className="rounded-full bg-gradient-to-r from-amber-400 to-orange-500 px-2.5 py-0.5 text-xs font-semibold text-white shadow-sm shadow-amber-500/30">
            Admin
          </span>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={handleLogout}>
            Logout
          </Button>
        }
      />

      <div className="border-b border-slate-200/60 bg-white/50 backdrop-blur-sm dark:border-slate-800/60 dark:bg-slate-900/50">
        <div className="mx-auto max-w-6xl px-4 py-3 sm:px-6">
          <nav className="flex gap-1 overflow-x-auto rounded-xl bg-slate-100/80 p-1 dark:bg-slate-800/50">
            {navItems.map((item) => {
              const isActive = item.exact
                ? pathname === item.href
                : pathname.startsWith(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "whitespace-nowrap rounded-lg px-4 py-2 text-sm font-medium transition-all duration-200",
                    isActive
                      ? "bg-white text-indigo-600 shadow-sm dark:bg-slate-900 dark:text-indigo-400"
                      : "text-slate-600 hover:bg-white/60 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-900/60 dark:hover:text-slate-200",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {title ? <PageHeader title={title} description={description} /> : null}
        <div className="animate-fade-in-up stagger-2">{children}</div>
      </main>
    </div>
  );
}
