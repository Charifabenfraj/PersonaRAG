"use client";

import { useState } from "react";
import { Loader2, Plus, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useWorkspace } from "@/contexts/workspace-context";
import { getApiErrorMessage } from "@/services/api";

/**
 * Blocks workspace pages until a workspace exists for the signed-in user.
 * Membership and tenant isolation are enforced by the backend; this gate
 * only handles onboarding.
 */
export function WorkspaceGate({ children }: { children: React.ReactNode }) {
  const { status, workspaces, error, refresh, createWorkspace } = useWorkspace();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Prerender only ever sees the initial "loading" state; the pages must
  // stay in the render tree then (instant-navigation validation). They
  // render their own skeletons until a workspace id is available.
  if (status === "loading") {
    return <>{children}</>;
  }

  if (status === "error") {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <Card className="max-w-md">
          <CardHeader>
            <CardTitle>Could not load workspaces</CardTitle>
            <CardDescription>{error}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button variant="outline" onClick={() => void refresh()}>
              <RefreshCw />
              Retry
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (workspaces.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <Card className="max-w-md">
          <CardHeader>
            <CardTitle>Create your first workspace</CardTitle>
            <CardDescription>
              A workspace keeps your documents, conversations and members
              isolated. You can invite teammates afterwards.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={() => setDialogOpen(true)}>
              <Plus />
              Create workspace
            </Button>
          </CardContent>
        </Card>

        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>New workspace</DialogTitle>
              <DialogDescription>
                Choose a name your team will recognise.
              </DialogDescription>
            </DialogHeader>
            <form
              className="space-y-4"
              onSubmit={async (event) => {
                event.preventDefault();
                const trimmed = name.trim();
                if (trimmed.length < 3) {
                  setFormError("Name must be at least 3 characters.");
                  return;
                }
                setSubmitting(true);
                setFormError(null);
                try {
                  await createWorkspace(trimmed);
                  setName("");
                  setDialogOpen(false);
                } catch (err) {
                  setFormError(getApiErrorMessage(err));
                } finally {
                  setSubmitting(false);
                }
              }}
            >
              {formError && <p className="text-sm text-destructive">{formError}</p>}
              <Input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="e.g. Research Team"
                maxLength={80}
                autoFocus
              />
              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setDialogOpen(false)}
                  disabled={submitting}
                >
                  Cancel
                </Button>
                <Button type="submit" disabled={submitting}>
                  {submitting && <Loader2 className="animate-spin" />}
                  Create
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    );
  }

  return <>{children}</>;
}
