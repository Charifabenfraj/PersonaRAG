"use client";

import { useEffect, useState } from "react";

import { Header } from "@/components/layout/header";
import {
  SIDEBAR_WIDTH,
  Sidebar,
  SidebarContent,
} from "@/components/layout/sidebar";
import { Logo } from "@/components/layout/logo";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";

const SIDEBAR_STATE_KEY = "personarag.sidebar.collapsed";

interface AppShellProps {
  children: React.ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem(SIDEBAR_STATE_KEY);
    if (stored === "1") setCollapsed(true);
    setHydrated(true);
  }, []);

  function toggleCollapse() {
    setCollapsed((prev) => {
      const next = !prev;
      window.localStorage.setItem(SIDEBAR_STATE_KEY, next ? "1" : "0");
      return next;
    });
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      {hydrated ? (
        <Sidebar collapsed={collapsed} onToggleCollapse={toggleCollapse} />
      ) : (
        <aside
          className="hidden shrink-0 border-r border-sidebar-border md:block"
          style={{ width: SIDEBAR_WIDTH }}
          aria-hidden
        >
          <div className="flex h-full flex-col bg-sidebar">
            <div className="flex h-18 items-center justify-center px-3">
              <Logo className="h-16" />
            </div>
          </div>
        </aside>
      )}

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent
          side="left"
          className="gap-0 p-0 sm:max-w-none"
          style={{ width: SIDEBAR_WIDTH }}
        >
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarContent collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <Header onOpenMenu={() => setMobileOpen(true)} />
        <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {children}
        </main>
      </div>
    </div>
  );
}
