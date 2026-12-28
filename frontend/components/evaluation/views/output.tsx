"use client";

import {
  ChartCard,
  KpiRow,
  SectionGrid,
  armLabel,
  formatCount,
  formatMetric,
  formatMs,
  formatUsd,
  shortModelName,
  stageLabel,
} from "@/components/evaluation/chart";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { GenerationReport, LatencyCostReport } from "@/types/evaluation";

export function GenerationView({ data }: { data: unknown }) {
  const report = data as GenerationReport;
  const results = report.results ?? [];
  const best = report.best_arm;
  const stats = report.statistics;

  const qualityData = results.map((result) => ({
    label: armLabel(result.arm),
    "Citation F1": result.macro_averages?.citation_f1 ?? 0,
    "Expectation overlap": result.macro_averages?.expectation_overlap ?? 0,
    "Passage overlap": result.macro_averages?.passage_overlap ?? 0,
  }));

  const latencyData = results.map((result) => ({
    label: armLabel(result.arm),
    "Avg generation": result.macro_averages?.avg_generation_ms ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Best arm",
            value: best ? armLabel(best.arm) : "—",
            hint: best?.selection_metric,
          },
          {
            label: "Expectation overlap",
            value: formatMetric(best?.expectation_overlap),
            hint: "Winning arm",
          },
          {
            label: "Citation F1",
            value: formatMetric(best?.citation_f1),
            hint: "Winning arm",
          },
          {
            label: "Primary model",
            value: report.primary_model
              ? shortModelName(report.primary_model)
              : "—",
            hint: stats
              ? `${stats.ok_cases ?? "—"}/${stats.total_cases ?? "—"} completed`
              : undefined,
          },
        ]}
      />

      <ChartCard
        title="Answer quality by context arm"
        description="Citation and overlap metrics per context configuration"
        data={qualityData}
        xKey="label"
        series={[
          { key: "Citation F1", label: "Citation F1" },
          { key: "Expectation overlap", label: "Expectation overlap" },
          { key: "Passage overlap", label: "Passage overlap" },
        ]}
        yDomain={[0, 1]}
        valueFormat={(value) => value.toFixed(2)}
      />

      <SectionGrid>
        <ChartCard
          title="Generation latency by arm"
          description="Average generation time per answer"
          data={latencyData}
          xKey="label"
          series={[{ key: "Avg generation", label: "Avg generation" }]}
          valueFormat={(value) => formatMs(value)}
        />
        <div className="overflow-x-auto rounded-lg border border-border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Arm</TableHead>
                <TableHead>Temperature</TableHead>
                <TableHead>Citation P</TableHead>
                <TableHead>Citation R</TableHead>
                <TableHead>Citation F1</TableHead>
                <TableHead>Overlap</TableHead>
                <TableHead>Latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {results.map((result) => (
                <TableRow key={result.arm}>
                  <TableCell>
                    <span className="font-medium">{armLabel(result.arm)}</span>
                    {result.role && (
                      <Badge variant="outline" className="ml-2 text-[10px]">
                        {result.role}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell>{result.temperature ?? "—"}</TableCell>
                  <TableCell>
                    {formatMetric(result.macro_averages?.citation_precision)}
                  </TableCell>
                  <TableCell>
                    {formatMetric(result.macro_averages?.citation_recall)}
                  </TableCell>
                  <TableCell>
                    {formatMetric(result.macro_averages?.citation_f1)}
                  </TableCell>
                  <TableCell>
                    {formatMetric(result.macro_averages?.expectation_overlap)}
                  </TableCell>
                  <TableCell>
                    {formatMs(result.macro_averages?.avg_generation_ms)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </SectionGrid>
    </div>
  );
}

export function LatencyCostView({ data }: { data: unknown }) {
  const report = data as LatencyCostReport;
  const stageSummary = report.phase2_stage_timing?.stage_summary ?? {};
  const cost = report.phase3_cost;
  const stats = report.statistics;
  const byModel = Object.entries(cost?.by_model ?? {});

  const stageData = Object.entries(stageSummary).map(([stage, stat]) => ({
    label: stageLabel(stage),
    Mean: stat?.mean ?? 0,
    "P95": stat?.p95 ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Total cost",
            value: formatUsd(cost?.total_cost_usd),
            hint: `${formatCount(cost?.generations_measured)} generations`,
          },
          {
            label: "Avg cost / query",
            value: formatUsd(cost?.avg_cost_usd_per_query),
            hint: report.primary_model
              ? shortModelName(report.primary_model)
              : undefined,
          },
          {
            label: "Total tokens",
            value: formatCount(cost?.total_tokens),
            hint: cost
              ? `${formatCount(cost.total_prompt_tokens)} in / ${formatCount(cost.total_completion_tokens)} out`
              : undefined,
          },
          {
            label: "Wall time",
            value: formatMs((stats?.wall_time_seconds ?? 0) * 1000),
            hint: stats
              ? `${stats.ok_cases ?? "—"}/${stats.total_cases ?? "—" } ok`
              : undefined,
          },
        ]}
      />

      <ChartCard
        title="Pipeline stage latency"
        description="Mean and P95 per stage across measured cases"
        data={stageData}
        xKey="label"
        series={[
          { key: "Mean", label: "Mean" },
          { key: "P95", label: "P95" },
        ]}
        xTickAngle={-30}
        valueFormat={(value) => formatMs(value)}
      />

      <KpiRow
        items={[
          {
            label: "Cost per 1,000 queries",
            value: formatUsd(cost?.projections?.["cost_usd_per_1000_queries"]),
            hint: "Linear projection",
          },
          {
            label: "Cost per 10,000 queries",
            value: formatUsd(cost?.projections?.["cost_usd_per_10000_queries"]),
            hint: "Linear projection",
          },
          {
            label: "Cost per 100,000 queries",
            value: formatUsd(cost?.projections?.["cost_usd_per_100000_queries"]),
            hint: "Linear projection",
          },
          {
            label: "Cold start",
            value: formatMs(report.phase2_stage_timing?.cold_start_ms),
            hint: "First-query penalty",
          },
        ]}
      />

      {byModel.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Model</TableHead>
                <TableHead>Calls</TableHead>
                <TableHead>Prompt tokens</TableHead>
                <TableHead>Completion tokens</TableHead>
                <TableHead>Cost</TableHead>
                <TableHead>Avg latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {byModel.map(([model, entry]) => (
                <TableRow key={model}>
                  <TableCell className="font-mono text-xs">{model}</TableCell>
                  <TableCell>{formatCount(entry?.count)}</TableCell>
                  <TableCell>{formatCount(entry?.prompt_tokens)}</TableCell>
                  <TableCell>{formatCount(entry?.completion_tokens)}</TableCell>
                  <TableCell>{formatUsd(entry?.cost_usd)}</TableCell>
                  <TableCell>{formatMs(entry?.generation_ms?.mean)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}

export function GenericView({ data }: { data: unknown }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-muted/30 p-4">
      <pre className="max-h-96 overflow-auto text-xs leading-relaxed">
        {JSON.stringify(data, null, 2)}
      </pre>
    </div>
  );
}
