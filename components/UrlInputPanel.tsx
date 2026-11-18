"use client";

import { useRef, useState } from "react";
import { api } from "../lib/api";

export type Lang = "en" | "vi";

interface Props {
  onStartCrawl: (urls: string[]) => void;
  isCrawling: boolean;
  lang?: Lang;
}

const MAX_URLS = 20;

const COPY = {
  en: {
    kicker: "INPUT WORKSPACE",
    urlsLabel: "URLS",
    pasteLabel: "Paste public URLs",
    onePerLine: "one per line",
    supported: "Supported: TikTok · Instagram · Facebook · Threads",
    overLimitHint: "Reduce this batch before extracting.",
    dedupHint: "Duplicates are removed automatically.",
    readingWorkbook: "Reading workbook…",
    dropXlsx: "Drop or browse XLSX",
    maxSize: "Max 4 MiB · session-only parsing",
    sheet: "Sheet",
    urlColumn: "URL column",
    applySelection: "Apply selection",
    maxUrlsError: `Maximum ${MAX_URLS} unique URLs per extraction.`,
    clearInput: "Clear input",
    startExtraction: "Start extraction",
    errUseXlsx: "Use an .xlsx workbook.",
    errTooLarge: "This workbook is larger than the 4 MiB limit.",
    errInspect: "Could not inspect workbook.",
    errColumn: "Could not read the selected column.",
  },
  vi: {
    kicker: "KHÔNG GIAN NHẬP LIỆU",
    urlsLabel: "LINKS",
    pasteLabel: "Dán danh sách link công khai",
    onePerLine: "mỗi dòng 1 link",
    supported: "Hỗ trợ: TikTok · Instagram · Facebook · Threads",
    overLimitHint: "Vui lòng giảm số lượng link trước khi chạy.",
    dedupHint: "Link trùng lặp sẽ tự động được lọc bỏ.",
    readingWorkbook: "Đang đọc file Excel…",
    dropXlsx: "Kéo thả hoặc chọn file XLSX",
    maxSize: "Tối đa 4 MiB · xử lý trực tiếp trên phiên",
    sheet: "Trang tính (Sheet)",
    urlColumn: "Cột chứa URL",
    applySelection: "Áp dụng lựa chọn",
    maxUrlsError: `Tối đa ${MAX_URLS} link duy nhất mỗi lần quét.`,
    clearInput: "Xoá dữ liệu nhập",
    startExtraction: "Bắt đầu thu thập",
    errUseXlsx: "Vui lòng chọn file định dạng .xlsx.",
    errTooLarge: "File vượt quá giới hạn 4 MiB.",
    errInspect: "Không thể đọc cấu trúc file Excel.",
    errColumn: "Không thể đọc cột dữ liệu đã chọn.",
  },
} as const;

export function UrlInputPanel({ onStartCrawl, isCrawling, lang = "vi" }: Props) {
  const t = COPY[lang];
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
    if (!nextFile.name.toLowerCase().endsWith(".xlsx")) { setError(t.errUseXlsx); return; }
    if (nextFile.size > 4 * 1024 * 1024) { setError(t.errTooLarge); return; }
    setUploading(true); setError(""); setFile(nextFile);
    try {
      const result = await api.extractUrls(nextFile, undefined, undefined, true);
      setSheets(result.sheet_names ?? []);
      setColumns(result.columns ?? []);
      setSheet(result.selected_sheet ?? result.sheet_names?.[0] ?? "");
      setColumn(result.columns?.[0] ?? "");
      setText(result.urls.join("\n"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t.errInspect);
    } finally { setUploading(false); }
  };

  const applySelection = async () => {
    if (!file) return;
    setUploading(true); setError("");
    try {
      const result = await api.extractUrls(file, sheet, column, false);
      setText(result.urls.join("\n"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t.errColumn);
    } finally { setUploading(false); }
  };

  return (
    <section className="input-workspace" aria-labelledby="input-heading">
      <div className="section-kicker"><span>{t.kicker}</span><span className={overLimit ? "limit danger" : "limit"}>{urls.length.toString().padStart(2, "0")} / {MAX_URLS} {t.urlsLabel}</span></div>
      <div className="input-grid">
        <div className="paste-zone">
          <label htmlFor="url-input">{t.pasteLabel} <span>{t.onePerLine}</span></label>
          <textarea id="url-input" value={text} onChange={(event) => setText(event.target.value)} disabled={isCrawling} placeholder={"https://www.tiktok.com/@creator/video/...\nhttps://www.instagram.com/p/..."} aria-describedby="url-help" />
          <div className="field-meta" id="url-help"><span>{t.supported}</span><span>{overLimit ? t.overLimitHint : t.dedupHint}</span></div>
        </div>
        <div className="upload-zone">
          <input ref={input} id="xlsx-input" type="file" accept=".xlsx" onChange={(event) => event.target.files?.[0] && inspectFile(event.target.files[0])} disabled={isCrawling || uploading} />
          <label htmlFor="xlsx-input" className="upload-card"><span className="upload-glyph">↥</span><strong>{uploading ? t.readingWorkbook : t.dropXlsx}</strong><span>{t.maxSize}</span></label>
          {file && <div className="selectors">
            <label>{t.sheet}<select value={sheet} onChange={(event) => setSheet(event.target.value)}>{sheets.map((name) => <option key={name}>{name}</option>)}</select></label>
            <label>{t.urlColumn}<select value={column} onChange={(event) => setColumn(event.target.value)}>{columns.map((name) => <option key={name}>{name}</option>)}</select></label>
            <button type="button" className="text-button" onClick={applySelection} disabled={uploading}>{t.applySelection}</button>
          </div>}
        </div>
      </div>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {overLimit && <p className="inline-error" role="alert">{t.maxUrlsError}</p>}
      <div className="input-actions"><button type="button" className="button secondary" onClick={() => { setText(""); setFile(null); setSheets([]); setColumns([]); if (input.current) input.current.value = ""; }} disabled={isCrawling || (!text && !file)}>{t.clearInput}</button><button type="button" className="button primary" onClick={() => onStartCrawl(urls.slice(0, MAX_URLS))} disabled={isCrawling || uploading || !urls.length || overLimit}>{t.startExtraction} <span aria-hidden="true">↗</span></button></div>
    </section>
  );
}
