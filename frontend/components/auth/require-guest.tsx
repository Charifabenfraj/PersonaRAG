"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { Logo } from "@/components/layout/logo";
import { useAuth } from "@/contexts/auth-context";

/** Redirects authenticated users away from the auth screens. */
export function RequireGuest({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") {
      router.replace("/dashboard");
    }
  }, [status, router]);

  // The session check only runs on the client, so during prerender (and the
  // first client render) status is "loading". The auth screens must stay in
  // the render tree in that state or Next.js drops them from instant-
  // navigation validation. Only the client-only "authenticated" state swaps
  // to a redirect notice.
  if (status === "authenticated") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <div className="flex items-center gap-3 text-muted-foreground">
          <Logo className="h-8" />
          <span className="text-sm">Redirecting…</span>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
