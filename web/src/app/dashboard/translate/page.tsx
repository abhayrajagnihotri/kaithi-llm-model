"use client";

import { DashboardShell } from "@/components/layout/DashboardShell";
import { AiTranslatePanel } from "@/components/ai/AiTranslatePanel";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuth } from "@/context/AuthContext";

export default function AiTranslatePage() {
  const { loading: authLoading } = useAuth();

  if (authLoading) {
    return <LoadingSpinner fullScreen label="Loading..." />;
  }

  return (
    <DashboardShell
      title="AI Translate"
      description="Upload a Kaithi image, enter Kaithi text, or use both to translate to Hindi."
    >
      <AiTranslatePanel />
    </DashboardShell>
  );
}
