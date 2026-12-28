"use client";

import {
  ChartCard,
  KpiRow,
  SectionGrid,
  armLabel,
  formatCount,
  formatMetric,
  formatMs,
  metricAt,
  shortModelName,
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
import type {
  ChunkingReport,
  EmbeddingReport,
  RetrievalReport,
  RerankingReport,
} from "@/types/evaluation";

export function ChunkingView({ data }: { data: unknown }) {
  const report = data as ChunkingReport;
  const configurations = report.configurations ?? [];
  const best = report.best_config;

  const chartData = configurations.map((config) => ({
    label: `size ${config.chunk_size}`,
    "NDCG@10": metricAt(config.macro_averages, "ndcg_at_10") ?? 0,
    MRR: metricAt(config.macro_averages, "mrr", "reciprocal_rank") ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Best configuration",
            value: best ? `size ${best.chunk_size}` : "—",
            hint: best ? `overlap ${best.chunk_overlap}` : undefined,
          },
          {
            label: "Best NDCG@10",
            value: formatMetric(best?.ndcg_at_10),
            hint: best?.selection_metric,
          },
          {
            label: "Best MRR",
            value: formatMetric(best?.mrr),
            hint: "Tiebreak metric",
          },
          {
            label: "Configurations",
            value: formatCount(configurations.length),
            hint: report.embedding_model,
          },
        ]}
      />

      <ChartCard
        title="Chunking configurations"
        description="Retrieval quality per chunk size (overlap varies)"
        data={chartData}
        xKey="label"
        series={[
          { key: "NDCG@10", label: "NDCG@10" },
          { key: "MRR", label: "MRR" },
        ]}
        yDomain={[0, 1]}
        valueFormat={(value) => value.toFixed(2)}
      />

      <div className="overflow-x-auto rounded-lg border border-border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Configuration</TableHead>
              <TableHead>Chunk size</TableHead>
              <TableHead>Overlap</TableHead>
              <TableHead>Chunks</TableHead>
              <TableHead>Avg tokens</TableHead>
              <TableHead>NDCG@10</TableHead>
              <TableHead>MRR</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {configurations.map((config) => (
              <TableRow key={config.config_key}>
                <TableCell className="font-mono text-xs">
                  {config.config_key}
                </TableCell>
                <TableCell>{config.chunk_size}</TableCell>
                <TableCell>{config.chunk_overlap}</TableCell>
                <TableCell>
                  {formatCount(config.chunk_statistics?.num_chunks)}
                </TableCell>
                <TableCell>
                  {formatCount(config.chunk_statistics?.avg_tokens)}
                </TableCell>
                <TableCell>
                  {formatMetric(metricAt(config.macro_averages, "ndcg_at_10"))}
                </TableCell>
                <TableCell>
                  {formatMetric(
                    metricAt(config.macro_averages, "mrr", "reciprocal_rank"),
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

export function EmbeddingView({ data }: { data: unknown }) {
  const report = data as EmbeddingReport;
  const models = report.models_evaluated ?? [];
  const best = report.best_model;

  const chartData = models.map((model) => ({
    label: shortModelName(model.model_name),
    "NDCG@10": metricAt(model.macro_averages, "ndcg_at_10") ?? 0,
    MRR: metricAt(model.macro_averages, "mrr", "reciprocal_rank") ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Best model",
            value: best ? shortModelName(best.model_name) : "—",
            hint: best?.selection_metric,
          },
          {
            label: "Best NDCG@10",
            value: formatMetric(best?.ndcg_at_10),
            hint: "Across the fixed corpus",
          },
          {
            label: "Best MRR",
            value: formatMetric(best?.mrr),
            hint: "Across the fixed corpus",
          },
          {
            label: "Models evaluated",
            value: formatCount(models.length),
            hint: "Same corpus for all models",
          },
        ]}
      />

      <ChartCard
        title="Embedding models"
        description="Retrieval quality with a fixed corpus and chunking setup"
        data={chartData}
        xKey="label"
        series={[
          { key: "NDCG@10", label: "NDCG@10" },
          { key: "MRR", label: "MRR" },
        ]}
        yDomain={[0, 1]}
        valueFormat={(value) => value.toFixed(2)}
      />

      <div className="overflow-x-auto rounded-lg border border-border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Model</TableHead>
              <TableHead>Dimension</TableHead>
              <TableHead>Load</TableHead>
              <TableHead>Corpus encode</TableHead>
              <TableHead>Query encode</TableHead>
              <TableHead>NDCG@10</TableHead>
              <TableHead>MRR</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {models.map((model) => (
              <TableRow key={model.model_name}>
                <TableCell>
                  <span className="block max-w-[16rem] truncate font-mono text-xs">
                    {model.model_name}
                  </span>
                  {model.role && (
                    <Badge variant="outline" className="mt-0.5 text-[10px]">
                      {model.role}
                    </Badge>
                  )}
                </TableCell>
                <TableCell>{model.embedding_dimension ?? "—"}</TableCell>
                <TableCell>{formatMs((model.load_time_seconds ?? 0) * 1000)}</TableCell>
                <TableCell>
                  {formatMs((model.corpus_encode_time_seconds ?? 0) * 1000)}
                </TableCell>
                <TableCell>{formatMs(model.avg_query_encode_ms)}</TableCell>
                <TableCell>
                  {formatMetric(metricAt(model.macro_averages, "ndcg_at_10"))}
                </TableCell>
                <TableCell>
                  {formatMetric(
                    metricAt(model.macro_averages, "mrr", "reciprocal_rank"),
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

export function RetrievalView({ data }: { data: unknown }) {
  const report = data as RetrievalReport;
  const results = report.results ?? [];
  const best = report.best_strategy;

  const ndcgData = results.map((result) => ({
    label: result.strategy,
    Candidate: metricAt(result.candidate_metrics?.macro, "ndcg_at_10") ?? 0,
    Reranked: metricAt(result.reranked_metrics?.macro, "ndcg_at_10") ?? 0,
  }));

  const mrrData = results.map((result) => ({
    label: result.strategy,
    Candidate:
      metricAt(result.candidate_metrics?.macro, "mrr", "reciprocal_rank") ?? 0,
    Reranked:
      metricAt(result.reranked_metrics?.macro, "mrr", "reciprocal_rank") ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Best strategy",
            value: best ? best.strategy : "—",
            hint: best?.selection_metric,
          },
          {
            label: "Candidate NDCG@10",
            value: formatMetric(best?.candidate_ndcg_at_10),
            hint: "Pure retrieval",
          },
          {
            label: "Reranked NDCG@10",
            value: formatMetric(best?.reranked_ndcg_at_10),
            hint: "End-to-end",
          },
          {
            label: "Reranked MRR",
            value: formatMetric(best?.reranked_mrr),
            hint: "End-to-end",
          },
        ]}
      />

      <SectionGrid>
        <ChartCard
          title="NDCG@10 by strategy"
          description="Candidate retrieval vs reranked end-to-end"
          data={ndcgData}
          xKey="label"
          series={[
            { key: "Candidate", label: "Candidate" },
            { key: "Reranked", label: "Reranked" },
          ]}
          yDomain={[0, 1]}
          valueFormat={(value) => value.toFixed(2)}
        />
        <ChartCard
          title="MRR by strategy"
          description="Candidate retrieval vs reranked end-to-end"
          data={mrrData}
          xKey="label"
          series={[
            { key: "Candidate", label: "Candidate" },
            { key: "Reranked", label: "Reranked" },
          ]}
          yDomain={[0, 1]}
          valueFormat={(value) => value.toFixed(2)}
        />
      </SectionGrid>
    </div>
  );
}

export function RerankingView({ data }: { data: unknown }) {
  const report = data as RerankingReport;
  const results = report.results ?? [];
  const best = report.best_arm;

  const ndcgData = results.map((result) => ({
    label: armLabel(result.arm),
    Filtered: metricAt(result.filtered_metrics?.macro, "ndcg_at_10") ?? 0,
    Reranked: metricAt(result.reranked_metrics?.macro, "ndcg_at_10") ?? 0,
  }));

  const mrrData = results.map((result) => ({
    label: armLabel(result.arm),
    Filtered:
      metricAt(result.filtered_metrics?.macro, "mrr", "reciprocal_rank") ?? 0,
    Reranked:
      metricAt(result.reranked_metrics?.macro, "mrr", "reciprocal_rank") ?? 0,
  }));

  return (
    <div className="space-y-4">
      <KpiRow
        items={[
          {
            label: "Best arm",
            value: best ? armLabel(best.arm) : "—",
            hint: best?.model_name ?? undefined,
          },
          {
            label: "Filtered NDCG@10",
            value: formatMetric(best?.filtered_ndcg_at_10),
            hint: best?.selection_metric,
          },
          {
            label: "Reranked NDCG@10",
            value: formatMetric(best?.reranked_ndcg_at_10),
            hint: "Winning arm",
          },
          {
            label: "Reranked MRR",
            value: formatMetric(best?.reranked_mrr),
            hint: "Winning arm",
          },
        ]}
      />

      <SectionGrid>
        <ChartCard
          title="NDCG@10 by reranking arm"
          description="Metadata filter baseline vs cross-encoder reranking"
          data={ndcgData}
          xKey="label"
          series={[
            { key: "Filtered", label: "Filtered" },
            { key: "Reranked", label: "Reranked" },
          ]}
          yDomain={[0, 1]}
          valueFormat={(value) => value.toFixed(2)}
        />
        <ChartCard
          title="MRR by reranking arm"
          description="Metadata filter baseline vs cross-encoder reranking"
          data={mrrData}
          xKey="label"
          series={[
            { key: "Filtered", label: "Filtered" },
            { key: "Reranked", label: "Reranked" },
          ]}
          yDomain={[0, 1]}
          valueFormat={(value) => value.toFixed(2)}
        />
      </SectionGrid>
    </div>
  );
}
