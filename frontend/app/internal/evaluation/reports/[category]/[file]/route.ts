import {
  authorizeRequest,
  readReportFile,
} from "@/lib/evaluation-reports";

interface ReportFileContext {
  params: Promise<{ category: string; file: string }>;
}

export async function GET(
  request: Request,
  context: ReportFileContext,
): Promise<Response> {
  const authorized = await authorizeRequest(request);
  if (!authorized) {
    return Response.json({ detail: "Authentication required." }, { status: 401 });
  }

  const { category, file } = await context.params;
  const data = await readReportFile(category, file);

  if (data === null) {
    return Response.json({ detail: "Report not found." }, { status: 404 });
  }

  return Response.json({ category, file, data });
}
