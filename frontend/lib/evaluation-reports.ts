import { promises as fs } from "fs";
import path from "path";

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

export function getReportsRoot(): string {
  return path.join(process.cwd(), "..", "reports");
}

export async function authorizeRequest(request: Request): Promise<boolean> {
  const authorization = request.headers.get("authorization");
  if (!authorization) return false;

  const backendUrl = process.env.BACKEND_API_URL ?? "http://localhost:8000";

  try {
    const response = await fetch(`${backendUrl}/auth/me`, {
      headers: { Authorization: authorization },
      cache: "no-store",
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function readReportCategory(
  category: string,
): Promise<ReportCategoryInfo | null> {
  if (!/^[a-z0-9_]+$/.test(category)) return null;

  const directory = path.join(getReportsRoot(), category);

  let entries;
  try {
    entries = await fs.readdir(directory, { withFileTypes: true });
  } catch {
    return null;
  }

  const files: ReportFileInfo[] = [];

  for (const entry of entries) {
    if (!entry.isFile() || !entry.name.endsWith(".json")) continue;
    if (!/^[a-zA-Z0-9_\-]+\.json$/.test(entry.name)) continue;

    try {
      const raw = await fs.readFile(path.join(directory, entry.name), "utf-8");
      const parsed = JSON.parse(raw) as {
        evaluation?: string;
        timestamp?: string;
      };
      files.push({
        name: entry.name,
        evaluation: typeof parsed.evaluation === "string" ? parsed.evaluation : null,
        timestamp: typeof parsed.timestamp === "string" ? parsed.timestamp : null,
        invalid: false,
      });
    } catch {
      files.push({
        name: entry.name,
        evaluation: null,
        timestamp: null,
        invalid: true,
      });
    }
  }

  files.sort((a, b) => b.name.localeCompare(a.name));

  return { category, files };
}

export async function readReportFile(
  category: string,
  fileName: string,
): Promise<unknown> {
  if (!/^[a-z0-9_]+$/.test(category)) return null;
  if (!/^[a-zA-Z0-9_\-]+\.json$/.test(fileName)) return null;

  const filePath = path.join(getReportsRoot(), category, fileName);

  try {
    const raw = await fs.readFile(filePath, "utf-8");
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}
