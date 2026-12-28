"use client";

import type { ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export interface ChartSeries {
  key: string;
  label: string;
}

const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-2)",
  "var(--chart-5)",
];

export interface ChartCardProps {
  title: string;
  description?: string;
  data: Array<Record<string, string | number>>;
  xKey: string;
  series: ChartSeries[];
  yDomain?: number[];
  height?: number;
  xTickAngle?: number;
  valueFormat?: (value: number) => string;
}

export function ChartCard({
  title,
  description,
  data,
  xKey,
  series,
  yDomain,
  height = 260,
  xTickAngle,
  valueFormat,
}: ChartCardProps) {
  const formatValue = (value: number) =>
    valueFormat ? valueFormat(value) : formatMetric(value);

  return (
    <Card className="border-border">
      <CardHeader className="pb-1">
        <CardTitle className="text-sm font-semibold">{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={height}>
          <BarChart
            data={data}
            margin={{
              top: 8,
              right: 8,
              bottom: xTickAngle ? 64 : 8,
              left: -12,
            }}
          >
            <CartesianGrid
              vertical={false}
              stroke="var(--border)"
              strokeDasharray="3 3"
            />
            <XAxis
              dataKey={xKey}
              tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              angle={xTickAngle ?? 0}
              textAnchor={xTickAngle ? "end" : "middle"}
              height={xTickAngle ? 64 : 32}
              interval={0}
            />
            <YAxis
              domain={yDomain ?? [0, "auto"]}
              tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={false}
              tickFormatter={formatValue}
              width={48}
            />
            <Tooltip
              cursor={{
                fill: "color-mix(in srgb, var(--muted) 70%, transparent)",
              }}
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontSize: 12,
              }}
              labelStyle={{ color: "var(--muted-foreground)" }}
              formatter={(value, name) => [
                typeof value === "number" ? formatValue(value) : String(value),
                name,
              ]}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            {series.map((entry, index) => (
              <Bar
                key={entry.key}
                dataKey={entry.key}
                name={entry.label}
                fill={SERIES_COLORS[index % SERIES_COLORS.length]}
                radius={[3, 3, 0, 0]}
                maxBarSize={56}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

export interface KpiItem {
  label: string;
  value: string;
  hint?: string;
}

export function KpiRow({ items }: { items: KpiItem[] }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
      {items.map((item) => (
        <div
          key={item.label}
          className="rounded-lg border border-border px-3.5 py-3"
        >
          <p className="text-xs text-muted-foreground">{item.label}</p>
          <p className="mt-1 truncate text-xl font-semibold tracking-tight">
            {item.value}
          </p>
          {item.hint && (
            <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
              {item.hint}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

export function SectionGrid({ children }: { children: ReactNode }) {
  return <div className="grid gap-4 lg:grid-cols-2">{children}</div>;
}

export function formatMetric(value: number | undefined | null): string {
  if (value === undefined || value === null || !Number.isFinite(value)) {
    return "—";
  }
  return value.toFixed(4);
}

export function formatCount(value: number | undefined | null): string {
  if (value === undefined || value === null || !Number.isFinite(value)) {
    return "—";
  }
  return value.toLocaleString();
}

export function formatMs(value: number | undefined | null): string {
  if (value === undefined || value === null || !Number.isFinite(value)) {
    return "—";
  }
  if (value >= 10_000) return `${(value / 1000).toFixed(1)} s`;
  if (value >= 100) return `${Math.round(value)} ms`;
  return `${value.toFixed(1)} ms`;
}

export function formatUsd(value: number | undefined | null): string {
  if (value === undefined || value === null || !Number.isFinite(value)) {
    return "—";
  }
  if (value === 0) return "$0";
  if (value < 0.01) return `$${value.toFixed(5)}`;
  return `$${value.toFixed(4)}`;
}

export function shortModelName(name: string): string {
  const parts = name.split("/");
  return parts[parts.length - 1];
}

export function stageLabel(stageKey: string): string {
  return stageKey.replace(/_ms$/, "").replace(/_/g, " ");
}

export function armLabel(arm: string): string {
  if (arm === "none") return "No reranker";
  return arm.replace(/_/g, " ");
}

export function metricAt(
  macro: Record<string, number | undefined> | undefined,
  ...keys: string[]
): number | undefined {
  if (!macro) return undefined;
  for (const key of keys) {
    const value = macro[key];
    if (value !== undefined && value !== null) return value;
  }
  return undefined;
}
