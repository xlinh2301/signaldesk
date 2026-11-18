"use client";

import { useRef, useState } from "react";
import { api } from "../lib/api";

interface Props { onStartCrawl: (urls: string[]) => void; isCrawling: boolean; }
const MAX_URLS = 20;

export function UrlInputPanel({ onStartCrawl, isCrawling }: Props) {
  const [text, setText] = useState("");
  const [uploading, setUploading] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [sheets, setSheets] = useState<string[]>([]);
  const [columns, setColumns] = useState<string[]>([]);
  const [sheet, setSheet] = useState("");
  const [column, setColumn] = useState("");
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const urls = text.split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
  const overLimit = urls.length > MAX_URLS;

  const inspectFile = async (nextFile: File) => {
    if (!nextFile.name.toLowerCase().endsWith(".xlsx")) { setError("Use an .xlsx workbook."); return; }
    if (nextFile.size > 4 * 1024 * 1024) { setError("This workbook is larger than the 4 MiB limit."); return; }
    setUploading(true); setError(""); setFile(nextFile);
    try {
      const result = await api.extractUrls(nextFile, undefined, undefined, true);
      setSheets(result.sheet_names ?? []);
      setColumns(result.columns ?? []);
      setSheet(result.selected_sheet ?? result.sheet_names?.[0] ?? "");
      setColumn(result.columns?.[0] ?? "");
      setText(result.urls.join("\n"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not inspect workbook.");
    } finally { setUploading(false); }
  };

  const applySelection = async () => {
    if (!file) return;
    setUploading(true); setError("");
    try {
      const result = await api.extractUrls(file, sheet, column, false);
      setText(result.urls.join("\n"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not read the selected column.");
    } finally { setUploading(false); }
  };

  return (
    <section className="input-workspace" aria-labelledby="input-heading">
      <div className="section-kicker"><span>INPUT WORKSPACE</span><span className={overLimit ? "limit danger" : "limit"}>{urls.length.toString().padStart(2, "0")} / {MAX_URLS} URLS</span></div>
      <div className="input-grid">
        <div className="paste-zone">
          <label htmlFor="url-input">Paste public URLs <span>one per line</span></label>
          <textarea id="url-input" value={text} onChange={(event) => setText(event.target.value)} disabled={isCrawling} placeholder={"https://www.tiktok.com/@creator/video/...\nhttps://www.instagram.com/p/..."} aria-describedby="url-help" />
          <div className="field-meta" id="url-help"><span>Supported: TikTok · Instagram · Facebook · Threads</span><span>{overLimit ? "Reduce this batch before extracting." : "Duplicates are removed automatically."}</span></div>
        </div>
        <div className="upload-zone">
          <input ref={input} id="xlsx-input" type="file" accept=".xlsx" onChange={(event) => event.target.files?.[0] && inspectFile(event.target.files[0])} disabled={isCrawling || uploading} />
          <label htmlFor="xlsx-input" className="upload-card"><span className="upload-glyph">↥</span><strong>{uploading ? "Reading workbook…" : "Drop or browse XLSX"}</strong><span>Max 4 MiB · session-only parsing</span></label>
          {file && <div className="selectors">
            <label>Sheet<select value={sheet} onChange={(event) => setSheet(event.target.value)}>{sheets.map((name) => <option key={name}>{name}</option>)}</select></label>
            <label>URL column<select value={column} onChange={(event) => setColumn(event.target.value)}>{columns.map((name) => <option key={name}>{name}</option>)}</select></label>
            <button type="button" className="text-button" onClick={applySelection} disabled={uploading}>Apply selection</button>
          </div>}
        </div>
      </div>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {overLimit && <p className="inline-error" role="alert">Maximum {MAX_URLS} unique URLs per extraction.</p>}
      <div className="input-actions"><button type="button" className="button secondary" onClick={() => { setText(""); setFile(null); setSheets([]); setColumns([]); if (input.current) input.current.value = ""; }} disabled={isCrawling || (!text && !file)}>Clear input</button><button type="button" className="button primary" onClick={() => onStartCrawl(urls.slice(0, MAX_URLS))} disabled={isCrawling || uploading || !urls.length || overLimit}>Start extraction <span aria-hidden="true">↗</span></button></div>
    </section>
  );
}
