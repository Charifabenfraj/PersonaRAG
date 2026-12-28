"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  FileText,
  LayoutDashboard,
  MessageCirclePlus,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
  Settings,
} from "lucide-react";

import { ConversationList } from "@/components/conversations/conversation-list";
import { Logo } from "@/components/layout/logo";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { UserMenu } from "@/components/layout/user-menu";
import { WorkspaceSwitcher } from "@/components/layout/workspace-switcher";
import { Button } from "@/components/ui/button";
import { cn } from "cn";

/** Expanded / collapsed widths — keep in sync with app-shell.tsx. */
export const SIDEBAR_WIDTH = 250;
export const SIDEBAR_COLLAPSED_WIDTH = 72;

interface SidebarContentProps {
  collapsed: boolean;
  onNavigate?: () => void;
  className?: string;
}

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "My Documents", icon: FileText },
  { href: "/evaluation", label: "Evaluation", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function SidebarContent({
  collapsed,
  onNavigate,
  className,
}: SidebarContentProps) {
  const pathname = usePathname();
  const router = useRouter();

  function startNewChat() {
    router.push("/chat");
    onNavigate?.();
  }

  return (
    <div
      className={cn(
        "flex h-full flex-col bg-sidebar text-sidebar-foreground",
        className,
      )}
    >
      {/* Brand */}
      <div
        className={cn(
          "flex h-18 shrink-0 items-center justify-center gap-2 border-b border-sidebar-border",
          collapsed ? "px-2" : "px-4",
        )}
      >
        <Link
          href="/dashboard"
          onClick={onNavigate}
          className="flex items-center overflow-hidden rounded-md"
          aria-label="PersonaRAG home"
        >
          <Logo className={collapsed ? "h-8" : "h-16"} />
        </Link>
      </div>

      {/* New chat */}
      <div className="shrink-0 px-3 pt-4 pb-2">
        <Button
          onClick={startNewChat}
          className={cn(
            "h-10 w-full gap-2 rounded-lg bg-linear-to-r from-primary to-dark-blue shadow-sm transition-all hover:shadow-md",
            collapsed && "px-0",
          )}
          aria-label="New chat"
        >
          <MessageCirclePlus />
          {!collapsed && "New chat"}
        </Button>
      </div>

      {/* Navigation */}
      <nav className="shrink-0 px-3 pt-2">
        {!collapsed && (
          <p className="px-2 pb-1.5 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
            Menu
          </p>
        )}
        <ul className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname.startsWith(item.href);

            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  title={collapsed ? item.label : undefined}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative flex h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors",
                    active
                      ? "bg-primary font-medium text-primary-foreground shadow-sm"
                      : "text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-foreground",
                    collapsed && "justify-center px-0",
                  )}
                >
                  <Icon className="size-4.5 shrink-0" />
                  {!collapsed && (
                    <span className="truncate">{item.label}</span>
                  )}
                  {active && !collapsed && (
                    <span
                      aria-hidden
                      className="absolute right-2.5 size-1.5 rounded-full bg-primary-foreground/60"
                    />
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Conversations */}
      {!collapsed && (
        <div className="mt-5 flex min-h-0 flex-1 flex-col px-3">
          <p className="px-2 pb-1.5 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
            Recent
          </p>
          <div className="min-h-0 flex-1 overflow-y-auto -mr-1 pr-1">
            <ConversationList onNavigate={onNavigate} />
          </div>
        </div>
      )}

      {/* Footer */}
      <div className="shrink-0 space-y-1.5 border-t border-sidebar-border p-3">
        {collapsed ? (
          <div className="flex flex-col items-center gap-1">
            <ThemeToggle align="center" />
            <UserMenu
              align="center"
              collapsed
              className="h-9 w-9 justify-center px-0"
            />
          </div>
        ) : (
          <>
            <WorkspaceSwitcher />
            <div className="flex items-center justify-between rounded-lg px-2 py-1 hover:bg-sidebar-accent">
              <span className="text-xs text-muted-foreground">Theme</span>
              <ThemeToggle align="end" />
            </div>
            <UserMenu align="end" className="w-full justify-start" />
          </>
        )}
      </div>
    </div>
  );
}

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
}

/** Fixed desktop sidebar. */
export function Sidebar({ collapsed, onToggleCollapse }: SidebarProps) {
  return (
    <aside
      className="relative hidden shrink-0 border-r border-sidebar-border transition-[width] duration-200 ease-out md:block"
      style={{ width: collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH }}
      aria-label="Main navigation"
    >
      <SidebarContent collapsed={collapsed} />
      <button
        type="button"
        onClick={onToggleCollapse}
        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        className="absolute -right-3 top-16 z-20 flex size-6 items-center justify-center rounded-full border border-border bg-background text-muted-foreground shadow-md transition-all hover:scale-110 hover:text-primary"
      >
        {collapsed ? (
          <PanelLeftOpen className="size-3.5" />
        ) : (
          <PanelLeftClose className="size-3.5" />
        )}
      </button>
    </aside>
  );
}
