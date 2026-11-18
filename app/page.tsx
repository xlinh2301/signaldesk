"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { api, CrawlResultRow } from "../lib/api";
import { UrlInputPanel } from "../components/UrlInputPanel";
import { CrawlerTable } from "../components/CrawlerTable";

const MAX_CONCURRENCY = 2;

function guessPlatform(url: string) {
  const value = url.toLowerCase();
  if (value.includes("tiktok.com")) return "TikTok";
  if (value.includes("facebook.com") || value.includes("fb.watch")) return "Facebook";
  if (value.includes("instagram.com")) return "Instagram";
  if (value.includes("threads.net")) return "Threads";
  return "Unknown";
}

export default function Home() {
  const [rows, setRows] = useState<CrawlResultRow[]>([]);
  const [isCrawling, setIsCrawling] = useState(false);

  const updateRow = useCallback((index: number, row: CrawlResultRow) => {
    setRows((current) => current.map((item, itemIndex) => itemIndex === index ? row : item));
  }, []);

  const crawlUrls = async (inputUrls: string[]) => {
    const urls = [...new Set(inputUrls.map((url) => url.trim()).filter(Boolean))];
    const initial = urls.map((url) => ({
      url,
      platform: guessPlatform(url),
      ok: false,
      view: null,
      like: null,
      comment: null,
      share: null,
      er: null,
      caption: null,
      author: null,
      error: null,
      status: "pending" as const,
    }));
    setRows(initial);
    setIsCrawling(true);
    let next = 0;

    const worker = async () => {
      while (next < initial.length) {
        const index = next++;
        updateRow(index, { ...initial[index], status: "crawling" });
        try {
          const result = await api.crawlOne(initial[index].url);
          updateRow(index, { ...result, status: result.ok ? "done" : "error" });
        } catch (error) {
          updateRow(index, {
            ...initial[index],
            status: "error",
            error: error instanceof Error ? error.message : "Crawl failed",
          });
        }
      }
    };

    await Promise.all(Array.from({ length: Math.min(MAX_CONCURRENCY, initial.length) }, worker));
    setIsCrawling(false);
  };

  const retryRow = async (index: number) => {
    const row = rows[index];
    if (!row) return;
    updateRow(index, { ...row, status: "crawling", error: null });
    try {
      const result = await api.crawlOne(row.url, true);
      updateRow(index, { ...result, status: result.ok ? "done" : "error" });
    } catch (error) {
      updateRow(index, { ...row, status: "error", error: error instanceof Error ? error.message : "Retry failed" });
    }
  };

  return (
    <div className="workbench-shell">
      <header className="workbench-header">
        <Link className="brand-mark" href="/" aria-label="Public Social Data Workbench home">
          <span className="brand-orbit" aria-hidden="true">✦</span>
          <span><strong>signal<span>desk</span></strong><small>PUBLIC SOCIAL DATA WORKBENCH</small></span>
        </Link>
        <div className="header-status"><span className="status-dot" /> No account required <span className="header-divider" /> Session-only workspace</div>
      </header>

      <main className="workbench-main">
        <section className="hero-copy">
          <p className="eyebrow">OPEN CRAWL SURFACE / 01</p>
          <h1>Turn public links into <em>usable signal.</em></h1>
          <p className="hero-description">Collect transparent social post metrics from the open web. Paste a batch, bring a workbook, and keep every result in this browser session.</p>
        </section>

        <UrlInputPanel onStartCrawl={crawlUrls} isCrawling={isCrawling} />

        <section className="pulse-rail" aria-live="polite">
          <div className={isCrawling ? "pulse-orb active" : "pulse-orb"} />
          <div><strong>{isCrawling ? "EXTRACTION PULSE" : rows.length ? "SESSION SNAPSHOT" : "READY TO EXTRACT"}</strong><span>{isCrawling ? "Two concurrent workers are processing your queue." : rows.length ? `${rows.filter((row) => row.status === "done" || row.status === "error").length} of ${rows.length} URLs resolved. Results live in memory.` : "Your workspace is idle until you submit public URLs."}</span></div>
          <div className="pulse-count">{rows.length ? `${rows.filter((row) => row.status === "done" || row.status === "error").length.toString().padStart(2, "0")} / ${rows.length.toString().padStart(2, "0")}` : "—"}</div>
        </section>

        <CrawlerTable rows={rows} onRowChange={updateRow} onRecrawlRow={retryRow} onClearRows={() => setRows([])} recrawlingIndices={new Set(rows.map((row, index) => row.status === "crawling" ? index : -1).filter((index) => index >= 0))} />

        <section className="support-grid" aria-label="Support and feature requests">
          <div className="support-card coffee-card">
            <div className="support-copy">
              <p className="eyebrow">BUY ME A COFFEE / SUPPORT</p>
              <h3>Thấy công cụ hữu ích? Mời mình ly cà phê nhé ☕</h3>
              <p>
                Quét mã QR bên cạnh để ủng hộ duy trì server &amp; proxy crawl miễn phí cho cộng đồng.
              </p>
              <a
                className="button secondary support-link"
                href="https://drive.google.com/file/d/1EhVygG6zxx0UhjPTsaY35pZtxPVe_Yhf/view?usp=sharing"
                target="_blank"
                rel="noreferrer"
              >
                Mở ảnh QR gốc ↗
              </a>
            </div>
            <a
              className="qr-frame"
              href="https://drive.google.com/file/d/1EhVygG6zxx0UhjPTsaY35pZtxPVe_Yhf/view?usp=sharing"
              target="_blank"
              rel="noreferrer"
              title="Quét mã QR ủng hộ"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="https://drive.google.com/thumbnail?id=1EhVygG6zxx0UhjPTsaY35pZtxPVe_Yhf&sz=w600"
                alt="QR chuyển khoản Buy Me a Coffee"
                loading="lazy"
              />
              <span>SCAN QR TO SUPPORT</span>
            </a>
          </div>

          <div className="support-card contact-card">
            <p className="eyebrow">CUSTOM FEATURES / CONTACT</p>
            <h3>Cần thêm tính năng hoặc tích hợp riêng?</h3>
            <p>
              Nếu bạn cần mở rộng thêm nền tảng, nâng giới hạn batch, xuất báo cáo tuỳ chỉnh hoặc hỗ trợ kỹ thuật, hãy liên hệ trực tiếp qua email:
            </p>
            <a className="contact-mail" href="mailto:nxlinh2301@gmail.com">
              ✉ nxlinh2301@gmail.com
            </a>
          </div>
        </section>
      </main>

      <footer className="workbench-footer">
        <span>BUILT FOR PUBLIC DATA WORKFLOWS</span>
        <span>CONTACT: <a href="mailto:nxlinh2301@gmail.com">NXLINH2301@GMAIL.COM</a> · NO LOGIN · NO HISTORY</span>
      </footer>
    </div>
  );
}
