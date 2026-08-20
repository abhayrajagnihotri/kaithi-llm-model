"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { AnimatedBackground } from "@/components/ui/AnimatedBackground";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuth } from "@/context/AuthContext";
import { getDashboardPathForRole } from "@/lib/auth/constants";
import type { UserRole } from "@/types/user";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requiredRole?: UserRole;
}

export function ProtectedRoute({
  children,
  requiredRole,
}: ProtectedRouteProps) {
  const router = useRouter();
  const { isAuthenticated, role, loading } = useAuth();

  useEffect(() => {
    if (loading) {
      return;
    }

    if (!isAuthenticated) {
      router.replace("/login");
      return;
    }

    if (requiredRole && role !== requiredRole) {
      router.replace(
        requiredRole === "admin" ? "/dashboard" : getDashboardPathForRole(role!),
      );
    }
  }, [loading, isAuthenticated, role, requiredRole, router]);

  if (loading) {
    return (
      <div className="relative min-h-full">
        <AnimatedBackground variant="subtle" />
        <LoadingSpinner fullScreen label="Checking authentication..." />
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  if (requiredRole && role !== requiredRole) {
    return null;
  }

  return <>{children}</>;
}
