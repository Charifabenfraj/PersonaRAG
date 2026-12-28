"use client";

import { Menu } from "lucide-react";

import { ThemeToggle } from "@/components/layout/theme-toggle";
import { UserMenu } from "@/components/layout/user-menu";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "@/contexts/workspace-context";

interface HeaderProps {
  onOpenMenu: () => void;
}

export function Header({ onOpenMenu }: HeaderProps) {
  const { headerTitle } = useWorkspace();

  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border px-3 sm:px-4">
      <Button
        variant="ghost"
        size="icon-sm"
        className="md:hidden"
        onClick={onOpenMenu}
        aria-label="Open navigation"
      >
        <Menu />
      </Button>

      <h1 className="min-w-0 flex-1 truncate text-sm font-semibold tracking-tight sm:text-base">
        {headerTitle || "PersonaRAG"}
      </h1>

      <div className="flex shrink-0 items-center gap-1">
        <ThemeToggle align="end" />
        <span className="md:hidden">
          <UserMenu align="end" />
        </span>
      </div>
    </header>
  );
}
