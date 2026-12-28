import { RequireAuth } from "@/components/auth/require-auth";
import { AppShell } from "@/components/layout/app-shell";
import { WorkspaceGate } from "@/components/layout/workspace-gate";
import { ConversationsProvider } from "@/contexts/conversations-context";
import { WorkspaceProvider } from "@/contexts/workspace-context";

export default function WorkspaceLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <RequireAuth>
      <WorkspaceProvider>
        <ConversationsProvider>
          <AppShell>
            <WorkspaceGate>{children}</WorkspaceGate>
          </AppShell>
        </ConversationsProvider>
      </WorkspaceProvider>
    </RequireAuth>
  );
}
