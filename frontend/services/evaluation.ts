import type {
  ReportCategoryInfo,
} from "@/types/evaluation";
import { STORAGE_KEYS } from "@/lib/constants";

export const CATEGORY_LABELS: Record<string, string> = {
  precision_recall: "Precision / Recall",
  mrr_ndcg: "MRR / NDCG",
  chunking_experiments: "Chunking",
  embedding_comparisons: "Embeddings",
  retrieval_comparisons: "Retrieval",
  reranking_comparisons: "Reranking",
  generation_comparisons: "Generation",
  latency_costs: "Latency & Cost",
};

export function categoryLabel(category: string): string {
  return (
    CATEGORY_LABELS[category] ??
    category
      .split("_")
      .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
      .join(" ")
  );
}

function authHeaders(): HeadersInit {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };

  if (typeof window !== "undefined") {
    const raw = window.localStorage.getItem(STORAGE_KEYS.auth);
    if (raw) {
      try {
        const { access_token } = JSON.parse(raw) as { access_token?: string };
        if (access_token) headers.Authorization = `Bearer ${access_token}`;
      } catch {
        /* handled by the auth guard */
      }
    }
  }

  return headers;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const body = (await response.json().catch(() => ({}))) as {
    detail?: string;
  } & T;

  if (!response.ok) {
    throw new Error(body.detail ?? `Request failed (${response.status}).`);
  }

  return body as T;
}

export async function listEvaluationReports(): Promise<ReportCategoryInfo[]> {
  const response = await fetch("/internal/evaluation/reports", {
    headers: authHeaders(),
    cache: "no-store",
  });
  const body = await parseResponse<{ categories: ReportCategoryInfo[] }>(response);
  return body.categories;
}

export async function fetchEvaluationReport(
  category: string,
  file: string,
): Promise<unknown> {
  const response = await fetch(
    `/internal/evaluation/reports/${encodeURIComponent(category)}/${encodeURIComponent(file)}`,
    { headers: authHeaders(), cache: "no-store" },
  );
  const body = await parseResponse<{ data: unknown }>(response);
  return body.data;
}
