"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { Logo } from "@/components/layout/logo";

export default function Home() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/dashboard");
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background">
      <div className="flex items-center gap-3 text-muted-foreground">
        <Logo className="h-8" />
        <span className="text-sm">Loading PersonaRAG…</span>
      </div>
    </div>
  );
}
