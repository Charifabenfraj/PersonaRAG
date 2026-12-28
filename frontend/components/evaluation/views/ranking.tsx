"use client";

import { ChartCard, KpiRow, formatCount, formatMetric, metricAt } from "@/components/evaluation/chart";
import type { MrrNdcgReport, PrecisionRecallReport } from "@/types/evaluation";

export function PrecisionRecallView({ data }: { data: unknown }) {
  const report = data as PrecisionRecallReport;
  const ks = report.k_values ?? [1, 3, 5, 10];
  const macro = report.macro_averages ?? {};
  const abstention = report.abstention_summary;

  const chartData = ks.map((k) => ({
    k: `@${k}`,
    Precision: metricAt(macro, `precision_at_${k}`) ?? 0,
    Recall: metricAt(macro, `recall_at_${k}`) ?? 0,
    NDCG: metricAt(macro, `ndcg_at_${k}`) ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Total cases",
            value: formatCount(report.total_cases),
            hint: "Benchmark questions",
          },
          {
            label: "Evaluable",
            value: formatCount(report.evaluable_cases),
            hint: "Used for macro averages",
          },
          {
            label: "Insufficient info",
            value: formatCount(report.insufficient_info_cases),
            hint: "Excluded from scoring",
          },
          {
            label: "Abstention cases",
            value: formatCount(abstention?.total_cases),
            hint: abstention
              ? `${abstention.cases_with_no_chunks_retrieved} with no chunks`
              : undefined,
          },
        ]}
      />

      <ChartCard
        title="Precision, recall and NDCG by cutoff"
        description="Macro averages across evaluable cases"
        data={chartData}
        xKey="k"
        series={[
          { key: "Precision", label: "Precision" },
          { key: "Recall", label: "Recall" },
          { key: "NDCG", label: "NDCG" },
        ]}
        yDomain={[0, 1]}
        valueFormat={(value) => value.toFixed(2)}
      />
    </div>
  );
}

export function MrrNdcgView({ data }: { data: unknown }) {
  const report = data as MrrNdcgReport;
  const ks = report.k_values ?? [1, 3, 5, 10];
  const macro = report.macro_averages ?? {};
  const stats = report.statistics;

  const chartData = ks.map((k) => ({
    k: `@${k}`,
    MRR: metricAt(macro, `mrr_at_${k}`) ?? 0,
    NDCG: metricAt(macro, `ndcg_at_${k}`) ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Overall MRR",
            value: formatMetric(macro.overall_mrr),
            hint: "Mean reciprocal rank",
          },
          {
            label: "MRR @10",
            value: formatMetric(metricAt(macro, "mrr_at_10")),
            hint: "At cutoff 10",
          },
          {
            label: "NDCG @10",
            value: formatMetric(metricAt(macro, "ndcg_at_10")),
            hint: "At cutoff 10",
          },
          {
            label: "Evaluable cases",
            value: formatCount(stats?.evaluable_cases),
            hint:
              stats?.excluded_insufficient_info !== undefined
                ? `${stats.excluded_insufficient_info} excluded`
                : undefined,
          },
        ]}
      />

      <ChartCard
        title="MRR and NDCG by cutoff"
        description="Macro averages across evaluable cases"
        data={chartData}
        xKey="k"
        series={[
          { key: "MRR", label: "MRR" },
          { key: "NDCG", label: "NDCG" },
        ]}
        yDomain={[0, 1]}
        valueFormat={(value) => value.toFixed(2)}
      />
    </div>
  );
}
