"use client";

import { useState } from "react";
import { api, CrawlResultRow } from "../lib/api";

interface Props {
  rows: CrawlResultRow[];
  onRowChange: (index: number, row: CrawlResultRow) => void;
  onRecrawlRow: (index: number) => void;
  onClearRows: () => void;
  recrawlingIndices: Set<number>;
}
export function CrawlerTable({ rows, onRowChange, onRecrawlRow, onClearRows, recrawlingIndices }: Props) {
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  if (!rows.length) return <section className="empty-state"><span className="empty-icon">◎</span><strong>Your result surface is clear.</strong><span>Submit public URLs above to populate the live data table.</span></section>;

  const done = rows.filter((row) => row.status === "done" || row.status === "error").length;
  const success = rows.filter((row) => row.ok).length;
  const download = async () => {
    setExporting(true); setError("");
    try {
      const blob = await api.exportXlsx(rows);
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a"); link.href = href; link.download = "signaldesk-export.xlsx"; link.click(); URL.revokeObjectURL(href);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Export failed."); }
    finally { setExporting(false); }
  };
  const number = (value: number | null) => value == null ? "—" : value.toLocaleString();
  const status = (row: CrawlResultRow) => row.status === "crawling" ? "RUNNING" : row.status === "pending" ? "QUEUED" : row.ok ? "CAPTURED" : "ERROR";

  return <section className="results-surface" aria-labelledby="results-heading">
    <div className="results-toolbar"><div><p className="section-kicker">LIVE RESULT MATRIX</p><h2 id="results-heading">{done} <span>/ {rows.length} resolved</span></h2><p className="results-subline">{success} successful captures · {rows.length - success} need attention</p></div><div className="toolbar-actions"><button type="button" className="button secondary" onClick={onClearRows} disabled={rows.some((row) => row.status === "crawling")}>Clear session</button><button type="button" className="button primary" onClick={download} disabled={exporting}>{exporting ? "Preparing…" : "Export XLSX ↗"}</button></div></div>
    {error && <p className="inline-error" role="alert">{error}</p>}
    <div className="table-scroll"><table><caption className="sr-only">Crawled social media metrics</caption><thead><tr><th>#</th><th>Signal</th><th>Status</th><th>Public URL</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>ER</th><th>Author</th><th>Caption</th><th>Action</th></tr></thead><tbody>{rows.map((row, index) => <tr key={`${row.url}-${index}`}><td className="row-number">{String(index + 1).padStart(2, "0")}</td><td><span className={`platform platform-${row.platform.toLowerCase()}`}>{row.platform}</span></td><td><span className={`row-status status-${row.status}`}><i />{status(row)}</span></td><td><a href={row.url} target="_blank" rel="noreferrer" className="url-cell">{row.url}</a></td><td>{number(row.view)}</td><td>{number(row.like)}</td><td>{number(row.comment)}</td><td>{number(row.share)}</td><td>{row.er == null ? "—" : `${row.er.toFixed(2)}%`}</td><td><input aria-label={`Author for row ${index + 1}`} value={row.author ?? ""} onChange={(event) => onRowChange(index, { ...row, author: event.target.value })} placeholder="—" /></td><td><input aria-label={`Caption for row ${index + 1}`} value={row.caption ?? ""} onChange={(event) => onRowChange(index, { ...row, caption: event.target.value })} placeholder="—" /></td><td><button type="button" className="retry-button" onClick={() => onRecrawlRow(index)} disabled={recrawlingIndices.has(index) || row.status === "crawling"}>{recrawlingIndices.has(index) ? "…" : "Retry"}</button>{row.error && <span className="row-error" title={row.error}>!</span>}</td></tr>)}</tbody></table></div>
  </section>;
}
