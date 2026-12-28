export function TypingIndicator() {
  return (
    <div className="flex gap-3">
      <span
        aria-hidden
        className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground"
      >
        <svg viewBox="0 0 24 24" fill="none" className="size-4">
          <path d="M12 3.5 20 8l-8 4.5L4 8l8-4.5Z" fill="currentColor" opacity="0.95" />
          <path
            d="M4.6 12.2 12 16.4l7.4-4.2"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity="0.7"
          />
        </svg>
      </span>

      <div className="flex items-center gap-1.5 rounded-2xl rounded-tl-sm border border-border bg-card px-4 py-3.5">
        <span className="size-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.2s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.1s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-primary" />
        <span className="ms-1 text-xs text-muted-foreground">
          Thinking…
        </span>
      </div>
    </div>
  );
}
