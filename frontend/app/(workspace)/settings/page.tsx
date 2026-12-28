"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useTheme } from "next-themes";
import { z } from "zod";
import {
  Briefcase,
  Building2,
  Check,
  Loader2,
  Monitor,
  Moon,
  Save,
  Sun,
  User,
  Users,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "cn";
import { useAuth } from "@/contexts/auth-context";
import { useWorkspace } from "@/contexts/workspace-context";
import { formatDate, formatShortDate, truncateId } from "@/lib/format";
import { getApiErrorMessage } from "@/services/api";
import {
  createProfessionalProfile,
  getProfessionalProfile,
  updateProfessionalProfile,
} from "@/services/profile";
import { getWorkspace, listMembers } from "@/services/workspaces";
import type {
  MembershipPublic,
  ProfessionalProfilePayload,
  ProfessionalProfilePublic,
  TenantPublic,
} from "@/types/api";

function splitItems(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

const profileSchema = z.object({
  job_title: z
    .string()
    .trim()
    .max(100, "Keep the job title under 100 characters."),
  domain: z.string().trim().max(100, "Keep the domain under 100 characters."),
  experience_years: z
    .string()
    .refine(
      (value) =>
        value.trim() === "" ||
        (/^\d+$/.test(value.trim()) && Number(value.trim()) <= 60),
      "Enter a whole number between 0 and 60.",
    ),
  skills: z
    .string()
    .refine(
      (value) =>
        splitItems(value).length <= 30 &&
        splitItems(value).every((item) => item.length <= 80),
      "Up to 30 skills, each at most 80 characters.",
    ),
  bio: z.string().max(2000, "Keep the bio under 2000 characters."),
  goals: z
    .string()
    .refine(
      (value) =>
        splitItems(value).length <= 20 &&
        splitItems(value).every((item) => item.length <= 300),
      "Up to 20 goals, each at most 300 characters.",
    ),
});

type ProfileValues = z.infer<typeof profileSchema>;

const EMPTY_VALUES: ProfileValues = {
  job_title: "",
  domain: "",
  experience_years: "",
  skills: "",
  bio: "",
  goals: "",
};

function toFormValues(profile: ProfessionalProfilePublic): ProfileValues {
  return {
    job_title: profile.job_title ?? "",
    domain: profile.domain ?? "",
    experience_years:
      profile.experience_years !== null ? String(profile.experience_years) : "",
    skills: profile.skills.join(", "),
    bio: profile.bio ?? "",
    goals: profile.goals.join(", "),
  };
}

function toPayload(values: ProfileValues): ProfessionalProfilePayload {
  return {
    job_title: values.job_title.trim() || null,
    domain: values.domain.trim() || null,
    experience_years: values.experience_years.trim()
      ? Number(values.experience_years.trim())
      : null,
    skills: splitItems(values.skills),
    bio: values.bio.trim() || null,
    goals: splitItems(values.goals),
  };
}

const THEME_OPTIONS = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
] as const;

const ROLE_VARIANT: Record<string, "default" | "secondary" | "outline"> = {
  owner: "default",
  admin: "secondary",
  member: "outline",
};

const STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive"> = {
  active: "default",
  pending: "secondary",
  suspended: "destructive",
};

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-border py-2.5 last:border-b-0 sm:flex-row sm:items-center sm:gap-4">
      <span className="w-40 shrink-0 text-xs text-muted-foreground">
        {label}
      </span>
      <span className="min-w-0 break-all text-sm">{value}</span>
    </div>
  );
}

export default function SettingsPage() {
  const { current, setHeaderTitle } = useWorkspace();
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();
  const tenantId = current?.tenant_id ?? null;

  const [mounted, setMounted] = useState(false);
  const [workspace, setWorkspace] = useState<TenantPublic | null>(null);
  const [members, setMembers] = useState<MembershipPublic[]>([]);
  const [membersLoading, setMembersLoading] = useState(true);
  const [membersError, setMembersError] = useState<string | null>(null);

  const [profile, setProfile] = useState<ProfessionalProfilePublic | null>(null);
  const [profileLoading, setProfileLoading] = useState(true);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileSaved, setProfileSaved] = useState(false);

  const form = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: EMPTY_VALUES,
  });

  useEffect(() => {
    setHeaderTitle("Settings");
  }, [setHeaderTitle]);

  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (!tenantId) return;
    let cancelled = false;

    setMembersLoading(true);
    setProfileLoading(true);

    void getWorkspace(tenantId)
      .then((data) => {
        if (!cancelled) setWorkspace(data);
      })
      .catch(() => {
        /* workspace details are non-critical */
      });

    void listMembers(tenantId)
      .then((data) => {
        if (!cancelled) {
          setMembers(data);
          setMembersError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) setMembersError(getApiErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setMembersLoading(false);
      });

    void getProfessionalProfile(tenantId)
      .then((data) => {
        if (cancelled) return;
        setProfile(data);
        form.reset(data ? toFormValues(data) : EMPTY_VALUES);
        setProfileError(null);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setProfileError(getApiErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setProfileLoading(false);
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenantId]);

  async function onSubmit(values: ProfileValues) {
    if (!tenantId) return;

    setProfileError(null);
    setProfileSaved(false);

    try {
      const payload = toPayload(values);
      const saved = profile
        ? await updateProfessionalProfile(tenantId, payload)
        : await createProfessionalProfile(tenantId, payload);
      setProfile(saved);
      setProfileSaved(true);
    } catch (err) {
      setProfileError(getApiErrorMessage(err));
    }
  }

  const activeTheme = mounted ? theme : undefined;

  return (
    <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin animate-in fade-in duration-300">
      <div className="mx-auto w-full max-w-5xl space-y-4 px-4 py-6 sm:px-6">
        {/* ---------------------------------------------------------- */}
        {/* Account                                                     */}
        {/* ---------------------------------------------------------- */}
        <Card className="border-border">
          <CardHeader className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-lg font-semibold tracking-tight">
              <User className="size-5 text-primary" />
              Account
            </CardTitle>
            <CardDescription>Your identity across all workspaces.</CardDescription>
          </CardHeader>
          <CardContent>
            {user ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-4 rounded-xl bg-linear-to-br from-primary to-dark-blue p-5 text-primary-foreground shadow-lg shadow-primary/20">
                  <span className="flex size-16 shrink-0 items-center justify-center rounded-full bg-pure-white/15 text-2xl font-semibold ring-2 ring-pure-white/25">
                    {(user.full_name ?? user.email)
                      .charAt(0)
                      .toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-lg font-semibold tracking-tight">
                      {user.full_name ?? "—"}
                    </p>
                    <p className="truncate text-sm text-pure-white/70">
                      {user.email}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <span className="rounded-full bg-pure-white/15 px-2.5 py-0.5 text-xs font-medium capitalize">
                        {current?.role ?? "Member"}
                      </span>
                      <span className="rounded-full border border-pure-white/25 px-2.5 py-0.5 text-xs text-pure-white/80">
                        {current?.tenant_name ?? "Workspace"}
                      </span>
                    </div>
                  </div>
                </div>
                <div>
                  <InfoRow label="Full name" value={user.full_name ?? "—"} />
                  <InfoRow label="Email" value={user.email} />
                  <InfoRow label="User ID" value={truncateId(user.id, 24)} />
                  <InfoRow
                    label="Member since"
                    value={formatDate(user.created_at)}
                  />
                </div>
              </div>
            ) : (
              <Skeleton className="h-40 w-full" />
            )}
          </CardContent>
        </Card>

        {/* ---------------------------------------------------------- */}
        {/* Appearance                                                  */}
        {/* ---------------------------------------------------------- */}
        <Card className="border-border">
          <CardHeader className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-lg font-semibold tracking-tight">
              <Sun className="size-5 text-primary" />
              Appearance
            </CardTitle>
            <CardDescription>
              Choose how PersonaRAG looks on this device.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-3 gap-3">
              {THEME_OPTIONS.map((option) => {
                const Icon = option.icon;
                const active = activeTheme === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => setTheme(option.value)}
                    aria-pressed={active}
                    className={cn(
                      "flex flex-col items-center gap-2 rounded-xl border px-3 py-5 transition-all",
                      active
                        ? "border-primary bg-primary/5 text-primary shadow-sm ring-2 ring-primary/25"
                        : "border-border text-muted-foreground hover:border-primary/40 hover:bg-accent/60 hover:text-foreground",
                    )}
                  >
                    <Icon className="size-5" />
                    <span className="flex items-center gap-1 text-xs font-medium">
                      {option.label}
                      {active && <Check className="size-3" />}
                    </span>
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>

        {/* ---------------------------------------------------------- */}
        {/* Professional profile                                        */}
        {/* ---------------------------------------------------------- */}
        <Card className="border-border">
          <CardHeader className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-lg font-semibold tracking-tight">
              <Briefcase className="size-5 text-primary" />
              Professional profile
            </CardTitle>
            <CardDescription>
              Used to tailor answers to your role and expertise in{" "}
              {current?.tenant_name ?? "this workspace"}.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {profileLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            ) : (
              <Form {...form}>
                <form
                  onSubmit={form.handleSubmit(onSubmit)}
                  className="space-y-4"
                  noValidate
                >
                  {profileError && (
                    <Alert variant="destructive">
                      <AlertTitle>Could not save profile</AlertTitle>
                      <AlertDescription>{profileError}</AlertDescription>
                    </Alert>
                  )}

                  {profileSaved && !profileError && (
                    <Alert>
                      <Check className="size-4" />
                      <AlertTitle>Profile saved</AlertTitle>
                      <AlertDescription>
                        Your professional profile has been updated.
                      </AlertDescription>
                    </Alert>
                  )}

                  <div className="grid gap-4 sm:grid-cols-2">
                    <FormField
                      control={form.control}
                      name="job_title"
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel>Job title</FormLabel>
                          <FormControl>
                            <Input
                              placeholder="Data Engineer"
                              autoComplete="organization-title"
                              {...field}
                            />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      )}
                    />

                    <FormField
                      control={form.control}
                      name="domain"
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel>Domain</FormLabel>
                          <FormControl>
                            <Input
                              placeholder="Supply chain analytics"
                              {...field}
                            />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      )}
                    />
                  </div>

                  <FormField
                    control={form.control}
                    name="experience_years"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Years of experience</FormLabel>
                        <FormControl>
                          <Input
                            inputMode="numeric"
                            placeholder="5"
                            className="sm:max-w-40"
                            {...field}
                          />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="skills"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Skills</FormLabel>
                        <FormControl>
                          <Input
                            placeholder="Python, SQL, Airflow, dbt"
                            {...field}
                          />
                        </FormControl>
                        <p className="text-xs text-muted-foreground">
                          Comma-separated, up to 30 skills.
                        </p>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="bio"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Bio</FormLabel>
                        <FormControl>
                          <Textarea
                            rows={4}
                            placeholder="A short summary of your background and what you work on…"
                            {...field}
                          />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="goals"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Goals</FormLabel>
                        <FormControl>
                          <Input
                            placeholder="Reduce reporting time, automate data quality checks"
                            {...field}
                          />
                        </FormControl>
                        <p className="text-xs text-muted-foreground">
                          Comma-separated, up to 20 goals.
                        </p>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <Button
                    type="submit"
                    disabled={form.formState.isSubmitting}
                  >
                    {form.formState.isSubmitting ? (
                      <Loader2 className="animate-spin" />
                    ) : (
                      <Save />
                    )}
                    {profile ? "Save changes" : "Create profile"}
                  </Button>
                </form>
              </Form>
            )}
          </CardContent>
        </Card>

        {/* ---------------------------------------------------------- */}
        {/* Workspace                                                   */}
        {/* ---------------------------------------------------------- */}
        <Card className="border-border">
          <CardHeader className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-lg font-semibold tracking-tight">
              <Building2 className="size-5 text-primary" />
              Workspace
            </CardTitle>
            <CardDescription>
              Details of the currently selected workspace.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!current ? (
              <Skeleton className="h-24 w-full" />
            ) : (
              <div>
                <InfoRow label="Name" value={current.tenant_name} />
                <InfoRow label="Slug" value={current.slug} />
                <InfoRow label="Your role" value={current.role} />
                <InfoRow
                  label="Description"
                  value={workspace?.description ?? "—"}
                />
                <InfoRow
                  label="Created"
                  value={
                    workspace ? formatDate(workspace.created_at) : "—"
                  }
                />
                <InfoRow label="Tenant ID" value={current.tenant_id} />
              </div>
            )}
          </CardContent>
        </Card>

        {/* ---------------------------------------------------------- */}
        {/* Members                                                     */}
        {/* ---------------------------------------------------------- */}
        <Card className="border-border">
          <CardHeader className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-lg font-semibold tracking-tight">
              <Users className="size-5 text-primary" />
              Members
            </CardTitle>
            <CardDescription>
              People with access to this workspace.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {membersLoading && (
              <div className="space-y-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            )}

            {!membersLoading && membersError && (
              <Alert variant="destructive">
                <AlertTitle>Could not load members</AlertTitle>
                <AlertDescription>{membersError}</AlertDescription>
              </Alert>
            )}

            {!membersLoading && !membersError && members.length === 0 && (
              <p className="py-4 text-center text-sm text-muted-foreground">
                No members found.
              </p>
            )}

            {!membersLoading && !membersError && members.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>User</TableHead>
                      <TableHead>Role</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="hidden sm:table-cell">
                        Joined
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {members.map((member) => (
                      <TableRow key={member.id}>
                        <TableCell className="font-mono text-xs">
                          {member.user_id === user?.id ? (
                            <span className="font-sans font-medium">
                              You ({truncateId(member.user_id, 8)})
                            </span>
                          ) : (
                            truncateId(member.user_id, 12)
                          )}
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={ROLE_VARIANT[member.role] ?? "outline"}
                            className="capitalize"
                          >
                            {member.role}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={
                              STATUS_VARIANT[member.status] ?? "outline"
                            }
                            className="capitalize"
                          >
                            {member.status}
                          </Badge>
                        </TableCell>
                        <TableCell className="hidden text-sm text-muted-foreground sm:table-cell">
                          {member.joined_at
                            ? formatShortDate(member.joined_at)
                            : "—"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
