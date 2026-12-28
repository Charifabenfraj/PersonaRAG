"use client";

import {
  ChunkingView,
  EmbeddingView,
  RetrievalView,
  RerankingView,
} from "@/components/evaluation/views/pipeline";
import {
  GenericView,
  GenerationView,
  LatencyCostView,
} from "@/components/evaluation/views/output";
import { MrrNdcgView, PrecisionRecallView } from "@/components/evaluation/views/ranking";

export function ReportView({
  category,
  data,
}: {
  category: string;
  data: unknown;
}) {
  switch (category) {
    case "precision_recall":
      return <PrecisionRecallView data={data} />;
    case "mrr_ndcg":
      return <MrrNdcgView data={data} />;
    case "chunking_experiments":
      return <ChunkingView data={data} />;
    case "embedding_comparisons":
      return <EmbeddingView data={data} />;
    case "retrieval_comparisons":
      return <RetrievalView data={data} />;
    case "reranking_comparisons":
      return <RerankingView data={data} />;
    case "generation_comparisons":
      return <GenerationView data={data} />;
    case "latency_costs":
      return <LatencyCostView data={data} />;
    default:
      return <GenericView data={data} />;
  }
}
