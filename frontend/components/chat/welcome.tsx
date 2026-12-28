"use client";

import { FileSearch, GitCompareArrows, ListChecks, MessageSquareText } from "lucide-react";

import { Logo } from "@/components/layout/logo";

interface WelcomeProps {
  onSuggestion: (text: string) => void;
}

const SUGGESTIONS = [
  {
    icon: FileSearch,
    title: "Summarise a document",
    text: "Summarise the key points of my uploaded documents in a short brief.",
  },
  {
    icon: ListChecks,
    title: "Extract action items",
    text: "Extract the action items and owners from my project notes.",
  },
  {
    icon: GitCompareArrows,
    title: "Compare sources",
    text: "Compare what my documents say about this topic and highlight conflicts.",
  },
  {
    icon: MessageSquareText,
    title: "Ask a specific question",
    text: "What do my documents say about the reporting requirements?",
  },
];

export function Welcome({ onSuggestion }: WelcomeProps) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-4 py-10 text-center">
      <Logo className="mb-4 h-14" />
      <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">
        What can I help you with?
      </h2>
      <p className="mt-2 max-w-md text-sm text-muted-foreground">
        Ask questions about the documents in this workspace. Every answer is
        grounded in your sources and comes with citations.
      </p>

      <div className="mt-8 grid w-full max-w-3xl gap-3 sm:grid-cols-2">
        {SUGGESTIONS.map((suggestion) => {
          const Icon = suggestion.icon;
          return (
            <button
              key={suggestion.title}
              type="button"
              onClick={() => onSuggestion(suggestion.text)}
              className="group rounded-xl border border-border bg-card p-3.5 text-left transition-colors hover:border-primary/50 hover:bg-accent/40"
            >
              <span className="mb-1.5 flex items-center gap-2 text-sm font-medium">
                <Icon className="size-4 text-primary" />
                {suggestion.title}
              </span>
              <span className="block text-xs leading-5 text-muted-foreground">
                {suggestion.text}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
