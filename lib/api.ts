export interface CrawlResultRow {
  url: string;
  platform: string;
  ok: boolean;
  view: number | null;
  like: number | null;
  comment: number | null;
  share: number | null;
  er: number | null;
  caption: string | null;
  author: string | null;
  error: string | null;
  status?: "pending" | "crawling" | "done" | "error";
}

export interface ExtractUrlsResponse {
  urls: string[];
  count: number;
  sheet_names?: string[];
  selected_sheet?: string;
  columns?: string[];
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
      if (Array.isArray(body?.detail)) message = body.detail.map((item: { msg?: string }) => item.msg || "Invalid input").join("; ");
    } catch {
      // Keep the status fallback for non-JSON errors.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const api = {
  async crawlOne(url: string, force = false): Promise<CrawlResultRow> {
    const response = await fetch("/api/crawler/one", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, force }),
    });
    return handleResponse<CrawlResultRow>(response);
  },

  async extractUrls(file: File, sheet?: string, urlColumn?: string, includeMetadata = false): Promise<ExtractUrlsResponse> {
    const form = new FormData();
    form.append("file", file);
    if (sheet) form.append("sheet", sheet);
    if (urlColumn) form.append("url_column", urlColumn);
    form.append("include_metadata", String(includeMetadata));
    const response = await fetch("/api/crawler/extract-urls", { method: "POST", body: form });
    return handleResponse<ExtractUrlsResponse>(response);
  },

  async exportXlsx(rows: CrawlResultRow[]): Promise<Blob> {
    const response = await fetch("/api/crawler/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rows: rows.map((row) => {
        const exportRow = { ...row };
        delete exportRow.status;
        return exportRow;
      }) }),
    });
    if (!response.ok) throw new Error(`Export failed with status ${response.status}`);
    return response.blob();
  },
};
