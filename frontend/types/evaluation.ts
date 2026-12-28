/**
 * TypeScript mirrors of the Phase 8 evaluation report JSON schemas in
 * `reports/`. Field names were taken from the generated files; optional
 * fields mark values that only some reports include.
 */

export interface RetrievalMacro {
  precision_at_1?: number;
  recall_at_1?: number;
  ndcg_at_1?: number;
  precision_at_3?: number;
  recall_at_3?: number;
  ndcg_at_3?: number;
  precision_at_5?: number;
  recall_at_5?: number;
  ndcg_at_5?: number;
  precision_at_10?: number;
  recall_at_10?: number;
  ndcg_at_10?: number;
  mrr?: number;
  reciprocal_rank?: number;
  [key: string]: number | undefined;
}

export interface EvaluationStatistics {
  total_cases?: number;
  evaluable_cases?: number;
  excluded_insufficient_info?: number;
  failed_cases?: number;
  ok_cases?: number;
  error_cases?: number;
  wall_time_seconds?: number;
}

export interface PrecisionRecallReport {
  evaluation: string;
  timestamp: string;
  benchmark_path?: string;
  total_cases?: number;
  successful_cases?: number;
  evaluable_cases?: number;
  insufficient_info_cases?: number;
  failed_cases?: number;
  k_values?: number[];
  retrieval_top_k?: number;
  macro_averages: RetrievalMacro;
  abstention_summary?: {
    total_cases: number;
    cases_with_no_chunks_retrieved: number;
    cases_with_chunks_retrieved: number;
  };
  statistics?: EvaluationStatistics;
}

export interface MrrNdcgMacro {
  mrr_at_1?: number;
  ndcg_at_1?: number;
  mrr_at_3?: number;
  ndcg_at_3?: number;
  mrr_at_5?: number;
  ndcg_at_5?: number;
  mrr_at_10?: number;
  ndcg_at_10?: number;
  overall_mrr?: number;
  [key: string]: number | undefined;
}

export interface MrrNdcgReport {
  evaluation: string;
  timestamp: string;
  k_values?: number[];
  macro_averages: MrrNdcgMacro;
  statistics?: EvaluationStatistics;
}

export interface ChunkStatistics {
  num_chunks?: number;
  avg_tokens?: number;
  min_tokens?: number;
  max_tokens?: number;
  total_tokens?: number;
  avg_chars?: number;
  [key: string]: number | undefined;
}

export interface ChunkConfiguration {
  config_key: string;
  chunk_size: number;
  chunk_overlap: number;
  chunk_statistics: ChunkStatistics;
  macro_averages: RetrievalMacro;
  execution_time_seconds?: number;
}

export interface ChunkingReport {
  evaluation: string;
  timestamp: string;
  embedding_model?: string;
  statistics?: EvaluationStatistics;
  configurations: ChunkConfiguration[];
  best_config?: {
    config_key: string;
    chunk_size: number;
    chunk_overlap: number;
    selection_metric?: string;
    ndcg_at_10?: number;
    mrr?: number;
  };
}

export interface EmbeddingModelResult {
  model_name: string;
  role?: string;
  embedding_dimension?: number;
  load_time_seconds?: number;
  corpus_encode_time_seconds?: number;
  avg_query_encode_ms?: number;
  macro_averages: RetrievalMacro;
}

export interface EmbeddingReport {
  evaluation: string;
  timestamp: string;
  statistics?: EvaluationStatistics;
  models_evaluated: EmbeddingModelResult[];
  best_model?: {
    model_name: string;
    selection_metric?: string;
    ndcg_at_10?: number;
    mrr?: number;
  };
}

export interface MetricsBlock {
  macro: RetrievalMacro;
}

export interface RetrievalResult {
  strategy: string;
  candidate_metrics: MetricsBlock;
  reranked_metrics: MetricsBlock;
  skipped_cases?: number;
  failed_cases?: number;
  execution_time_seconds?: number;
}

export interface RetrievalReport {
  evaluation: string;
  timestamp: string;
  strategies_tested?: string[];
  statistics?: EvaluationStatistics;
  results: RetrievalResult[];
  best_strategy?: {
    strategy: string;
    selection_metric?: string;
    candidate_ndcg_at_10?: number;
    candidate_mrr?: number;
    reranked_ndcg_at_10?: number;
    reranked_mrr?: number;
  };
}

export interface RerankingResult {
  arm: string;
  role?: string;
  model_name?: string | null;
  filtered_metrics: MetricsBlock;
  reranked_metrics: MetricsBlock;
  skipped_cases?: number;
  failed_cases?: number;
  execution_time_seconds?: number;
}

export interface RerankingReport {
  evaluation: string;
  timestamp: string;
  arms_tested?: string[];
  statistics?: EvaluationStatistics;
  results: RerankingResult[];
  best_arm?: {
    arm: string;
    model_name?: string | null;
    selection_metric?: string;
    reranked_ndcg_at_10?: number;
    reranked_mrr?: number;
    filtered_ndcg_at_10?: number;
    filtered_mrr?: number;
  };
}

export interface GenerationMacro {
  completed_count?: number;
  insufficient_count?: number;
  error_count?: number;
  citation_precision?: number;
  citation_recall?: number;
  citation_f1?: number;
  expectation_overlap?: number;
  passage_overlap?: number;
  abstention_expectation_overlap?: number;
  avg_generation_ms?: number;
  avg_answer_length?: number;
  [key: string]: number | undefined;
}

export interface GenerationResult {
  arm: string;
  role?: string;
  temperature?: number | null;
  max_context_tokens?: number | null;
  macro_averages: GenerationMacro;
  execution_time_seconds?: number;
}

export interface GenerationReport {
  evaluation: string;
  timestamp: string;
  primary_model?: string;
  fallback_model?: string;
  arms_tested?: string[];
  metrics?: string[];
  statistics?: EvaluationStatistics;
  results: GenerationResult[];
  best_arm?: {
    arm: string;
    selection_metric?: string;
    expectation_overlap?: number;
    citation_f1?: number;
    abstention_overlap?: number;
  };
}

export interface StageStat {
  n: number;
  min: number;
  mean: number;
  p50: number;
  p95: number;
  max: number;
}

export interface CostByModel {
  count?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  cost_usd?: number;
  generation_ms?: StageStat;
  pricing_usd_per_1m?: { input: number; output: number };
}

export interface LatencyCostReport {
  evaluation: string;
  timestamp: string;
  primary_model?: string;
  fallback_model?: string;
  pricing?: { usd_per_1m_tokens?: Record<string, number>; source?: string };
  statistics?: EvaluationStatistics;
  phase2_stage_timing?: {
    cold_start_ms?: number;
    stage_summary: Record<string, StageStat>;
    per_case?: unknown[];
  };
  phase3_cost?: {
    total_prompt_tokens?: number;
    total_completion_tokens?: number;
    total_tokens?: number;
    total_cost_usd?: number;
    generations_measured?: number;
    avg_prompt_tokens?: number;
    avg_completion_tokens?: number;
    avg_cost_usd_per_query?: number;
    projections?: Record<string, number>;
    by_model?: Record<string, CostByModel>;
  };
}

export type EvaluationReport =
  | PrecisionRecallReport
  | MrrNdcgReport
  | ChunkingReport
  | EmbeddingReport
  | RetrievalReport
  | RerankingReport
  | GenerationReport
  | LatencyCostReport;

export interface ReportFileInfo {
  name: string;
  evaluation: string | null;
  timestamp: string | null;
  invalid: boolean;
}

export interface ReportCategoryInfo {
  category: string;
  files: ReportFileInfo[];
}
