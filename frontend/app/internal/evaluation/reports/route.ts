import { promises as fs } from "fs";
import type { Dirent } from "fs";

import {
  authorizeRequest,
  getReportsRoot,
  readReportCategory,
  type ReportCategoryInfo,
} from "@/lib/evaluation-reports";

export async function GET(request: Request): Promise<Response> {
  const authorized = await authorizeRequest(request);
  if (!authorized) {
    return Response.json({ detail: "Authentication required." }, { status: 401 });
  }

  let entries: Dirent[];
  try {
    entries = await fs.readdir(getReportsRoot(), { withFileTypes: true });
  } catch {
    return Response.json(
      { detail: "Evaluation reports directory is unavailable." },
      { status: 503 },
    );
  }

  const categories: ReportCategoryInfo[] = [];

  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const info = await readReportCategory(entry.name);
    if (info && info.files.length > 0) categories.push(info);
  }

  categories.sort((a, b) => a.category.localeCompare(b.category));

  return Response.json({ categories });
}
