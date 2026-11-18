"use client";

import { useState } from "react";
import { api, CrawlResultRow } from "../lib/api";
import type { Lang } from "./UrlInputPanel";

interface Props {
  rows: CrawlResultRow[];
  onRowChange: (index: number, row: CrawlResultRow) => void;
  onRecrawlRow: (index: number) => void;
  onClearRows: () => void;
  recrawlingIndices: Set<number>;
  lang?: Lang;
}

const COPY = {
  en: {
    emptyTitle: "Your result surface is clear.",
    emptySub: "Submit public URLs above to populate the live data table.",
    kicker: "LIVE RESULT MATRIX",
    resolved: "resolved",
    subline: (ok: number, err: number) => `${ok} successful captures · ${err} need attention`,
    clearSession: "Clear session",
    preparing: "Preparing…",
    exportXlsx: "Export XLSX ↗",
    exportFailed: "Export failed.",
    captionSr: "Crawled social media metrics",
    headers: ["#", "Signal", "Status", "Public URL", "Views", "Likes", "Comments", "Shares", "ER", "Author", "Caption", "Action"],
    statusRunning: "RUNNING",
    statusQueued: "QUEUED",
    statusCaptured: "CAPTURED",
    statusError: "ERROR",
    retry: "Retry",
  },
  vi: {
    emptyTitle: "Bảng kết quả đang trống.",
    emptySub: "Nhập danh sách link hoặc tải file Excel ở trên để bắt đầu thu thập chỉ số.",
    kicker: "BẢNG KẾT QUẢ TRỰC TIẾP",
    resolved: "đã xử lý",
    subline: (ok: number, err: number) => `${ok} thành công · ${err} cần kiểm tra lại`,
    clearSession: "Xoá phiên",
    preparing: "Đang xuất…",
    exportXlsx: "Xuất XLSX ↗",
    exportFailed: "Xuất file thất bại.",
    captionSr: "Bảng chỉ số mạng xã hội đã thu thập",
    headers: ["#", "Nền tảng", "Trạng thái", "Đường dẫn", "Lượt xem", "Lượt thích", "Bình luận", "Chia sẻ", "ER", "Tác giả", "Nội dung", "Thao tác"],
    statusRunning: "ĐANG CHẠY",
    statusQueued: "CHỜ XỬ LÝ",
    statusCaptured: "HOÀN TẤT",
    statusError: "LỖI",
    retry: "Thử lại",
  },
} as const;

export function CrawlerTable({
  rows,
  onRowChange,
  onRecrawlRow,
  onClearRows,
  recrawlingIndices,
  lang = "vi",
}: Props) {
  const t = COPY[lang];
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  if (!rows.length) {
    return (
      <section className="empty-state">
        <span className="empty-icon">◎</span>
        <strong>{t.emptyTitle}</strong>
        <span>{t.emptySub}</span>
      </section>
    );
  }

  const done = rows.filter((row) => row.status === "done" || row.status === "error").length;
  const success = rows.filter((row) => row.ok).length;
  const download = async () => {
    setExporting(true);
    setError("");
    try {
      const blob = await api.exportXlsx(rows);
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = href;
      link.download = "signaldesk-export.xlsx";
      link.click();
      URL.revokeObjectURL(href);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t.exportFailed);
    } finally {
      setExporting(false);
    }
  };
  const number = (value: number | null) => (value == null ? "—" : value.toLocaleString());
  const status = (row: CrawlResultRow) =>
    row.status === "crawling"
      ? t.statusRunning
      : row.status === "pending"
      ? t.statusQueued
      : row.ok
      ? t.statusCaptured
      : t.statusError;

  return (
    <section className="results-surface" aria-labelledby="results-heading">
      <div className="results-toolbar">
        <div>
          <p className="section-kicker">{t.kicker}</p>
          <h2 id="results-heading">
            {done} <span>/ {rows.length} {t.resolved}</span>
          </h2>
          <p className="results-subline">{t.subline(success, rows.length - success)}</p>
        </div>
        <div className="toolbar-actions">
          <button
            type="button"
            className="button secondary"
            onClick={onClearRows}
            disabled={rows.some((row) => row.status === "crawling")}
          >
            {t.clearSession}
          </button>
          <button type="button" className="button primary" onClick={download} disabled={exporting}>
            {exporting ? t.preparing : t.exportXlsx}
          </button>
        </div>
      </div>
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      <div className="table-scroll">
        <table>
          <caption className="sr-only">{t.captionSr}</caption>
          <thead>
            <tr>
              {t.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={`${row.url}-${index}`}>
                <td data-label={t.headers[0]} className="row-number">
                  {String(index + 1).padStart(2, "0")}
                </td>
                <td data-label={t.headers[1]}>
                  <span className={`platform platform-${row.platform.toLowerCase()}`}>{row.platform}</span>
                </td>
                <td data-label={t.headers[2]}>
                  <span className={`row-status status-${row.status}`}>
                    <i />
                    {status(row)}
                  </span>
                </td>
                <td data-label={t.headers[3]} className="td-url">
                  <a href={row.url} target="_blank" rel="noreferrer" className="url-cell">
                    {row.url}
                  </a>
                </td>
                <td data-label={t.headers[4]}>{number(row.view)}</td>
                <td data-label={t.headers[5]}>{number(row.like)}</td>
                <td data-label={t.headers[6]}>{number(row.comment)}</td>
                <td data-label={t.headers[7]}>{number(row.share)}</td>
                <td data-label={t.headers[8]}>{row.er == null ? "—" : `${row.er.toFixed(2)}%`}</td>
                <td data-label={t.headers[9]} className="td-input">
                  <input
                    aria-label={`Author for row ${index + 1}`}
                    value={row.author ?? ""}
                    onChange={(event) => onRowChange(index, { ...row, author: event.target.value })}
                    placeholder="—"
                  />
                </td>
                <td data-label={t.headers[10]} className="td-input">
                  <input
                    aria-label={`Caption for row ${index + 1}`}
                    value={row.caption ?? ""}
                    onChange={(event) => onRowChange(index, { ...row, caption: event.target.value })}
                    placeholder="—"
                  />
                </td>
                <td data-label={t.headers[11]} className="td-action">
                  <button
                    type="button"
                    className="retry-button"
                    onClick={() => onRecrawlRow(index)}
                    disabled={recrawlingIndices.has(index) || row.status === "crawling"}
                  >
                    {recrawlingIndices.has(index) ? "…" : t.retry}
                  </button>
                  {row.error && (
                    <span className="row-error" title={row.error}>
                      !
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
