"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/admin", label: "Overview", exact: true },
  { href: "/admin/uploads", label: "All Uploads" },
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
    <div className="min-h-full bg-slate-50 dark:bg-slate-950">
      <Navbar
        maxWidth="6xl"
        badge={
          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
            Admin
          </span>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={handleLogout}>
            Logout
          </Button>
        }
      />

      <div className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4 sm:px-6">
          {navItems.map((item) => {
            const isActive = item.exact
              ? pathname === item.href
              : pathname.startsWith(item.href);

            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "whitespace-nowrap border-b-2 px-4 py-3 text-sm font-medium transition",
                  isActive
                    ? "border-indigo-600 text-indigo-600 dark:border-indigo-400 dark:text-indigo-400"
                    : "border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {title ? (
          <div className="mb-8">
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{title}</h1>
            {description ? (
              <p className="mt-1 text-slate-600 dark:text-slate-400">{description}</p>
            ) : null}
          </div>
        ) : null}
        {children}
      </main>
    </div>
  );
}
