import {
  FileText,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { RequireGuest } from "@/components/auth/require-guest";
import { Logo } from "@/components/layout/logo";
import { ThemeToggle } from "@/components/layout/theme-toggle";

const FEATURES = [
  {
    icon: MessageSquareText,
    title: "Ask anything",
    description: "Natural questions about your own documents.",
  },
  {
    icon: FileText,
    title: "Grounded answers",
    description: "Every response cites its sources, page by page.",
  },
  {
    icon: ShieldCheck,
    title: "Private by design",
    description: "Your workspaces and files stay isolated and secure.",
  },
] as const;

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative grid min-h-screen grid-cols-1 bg-background lg:grid-cols-[1fr_minmax(0,1fr)]">
      {/* Brand panel */}
      <aside className="relative hidden overflow-hidden bg-navy text-pure-white lg:flex lg:flex-col">
        {/* Decorative glows */}
        <div
          aria-hidden
          className="pointer-events-none absolute -left-32 -top-32 size-96 rounded-full bg-primary-blue/40 blur-3xl"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -bottom-40 -right-24 size-[28rem] rounded-full bg-soft-blue/20 blur-3xl"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[linear-gradient(rgba(253,255,255,0.05)_1px,transparent_1px),linear-gradient(90deg,rgba(253,255,255,0.05)_1px,transparent_1px)] bg-[size:44px_44px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_40%,black,transparent)]"
        />

        <div className="relative z-10 flex h-full flex-col justify-center p-10 xl:p-14">
          <div className="space-y-10">
            <div className="space-y-4">
              <span className="inline-flex items-center gap-2 rounded-full border border-soft-blue/30 bg-soft-blue/10 px-3 py-1 text-xs font-medium text-soft-blue">
                <Sparkles className="size-3.5" />
                Personalized RAG
              </span>
              <h1 className="max-w-md text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
                Your documents,
                <br />
                <span className="text-soft-blue">answered with sources.</span>
              </h1>
              <p className="max-w-md text-sm leading-relaxed text-soft-blue/80 xl:text-base">
                Upload PDFs, images and notes — then ask anything. PersonaRAG
                retrieves the right passages and answers with page-level
                citations.
              </p>
            </div>

            <ul className="space-y-5">
              {FEATURES.map((feature) => (
                <li key={feature.title} className="flex items-start gap-3.5">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-soft-blue/25 bg-soft-blue/10 text-soft-blue">
                    <feature.icon className="size-4.5" />
                  </span>
                  <span className="space-y-0.5">
                    <span className="block text-sm font-medium text-pure-white">
                      {feature.title}
                    </span>
                    <span className="block text-sm text-soft-blue/70">
                      {feature.description}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <p className="text-xs text-soft-blue/50">
          </p>
        </div>
      </aside>

      {/* Form side */}
      <div className="flex min-h-screen flex-col">
        <header className="relative flex items-center justify-center px-6 py-4">
          <Logo className="h-20 xl:h-24" />
          <ThemeToggle className="absolute top-1/2 right-6 -translate-y-1/2" />
        </header>

        <main className="flex flex-1 items-center justify-center px-4 pb-8">
          <div className="w-full max-w-md">
            <RequireGuest>{children}</RequireGuest>
          </div>
        </main>

       
      </div>
    </div>
  );
}
