"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { Logo } from "@/components/layout/logo";
import { useAuth } from "@/contexts/auth-context";

/** Guards workspace routes behind an authenticated session. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [status, router]);

  // While status is "loading" (the state prerender sees) the workspace pages
  // must stay in the render tree so instant-navigation validation can run.
  // Only the client-only "unauthenticated" state swaps to a notice.
  if (status === "unauthenticated") {
    return (
      <div className="flex h-dvh items-center justify-center bg-background">
        <div className="flex items-center gap-3 text-muted-foreground">
          <Logo className="h-8" />
          <span className="text-sm">Redirecting to sign in…</span>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
