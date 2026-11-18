"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { api, CrawlResultRow } from "../lib/api";
import { Lang, UrlInputPanel } from "../components/UrlInputPanel";
import { CrawlerTable } from "../components/CrawlerTable";
import { CrawlBoopBot } from "../components/CrawlBoopBot";
import { SeasonalScene } from "../components/SeasonalScene";

const MAX_CONCURRENCY = 2;

const PAGE_COPY = {
  en: {
    brandSub: "SOCIAL DATA WORKBENCH",
    noAccount: "No login required",
    sessionOnly: "Instant browser session",
    heroTitle: "Turn social links into ",
    heroEm: "actionable metrics.",
    heroDesc:
      "Extract Views, Likes, Comments, Shares & ER% from TikTok, Facebook, Instagram, and Threads — paste links or drop an .xlsx file.",
    pulseActiveTitle: "LIVE EXTRACTION IN PROGRESS",
    pulseSnapTitle: "SESSION SNAPSHOT",
    pulseIdleTitle: "READY TO EXTRACT",
    pulseActiveDesc: "Two parallel workers are fetching live metrics from social platforms.",
    pulseSnapDesc: (done: number, total: number) =>
      `Resolved ${done} of ${total} URLs. Edit any cell inline before exporting to Excel.`,
    pulseIdleDesc: "Paste public URLs or upload an .xlsx file above to start crawling.",
    coffeeTitle: "Buy me a coffee ☕",
    coffeeDesc: "Scan MoMo / VietQR (Napas 247) to support free server & proxy upkeep.",
    qrAlt: "MoMo / VietQR donation code - NGUYEN XUAN LINH",
    contactTitle: "Need custom features or higher limits?",
    contactDesc: "Contact via email for additional platforms, larger batch limits, or private API integration:",
    footerLeft: "SIGNALDESK · PUBLIC SOCIAL ANALYTICS WORKBENCH",
    footerRightSuffix: "NO LOGIN · NO DATABASE HISTORY",
  },
  vi: {
    brandSub: "CÔNG CỤ THU THẬP DỮ LIỆU MXH",
    noAccount: "Không cần đăng nhập",
    sessionOnly: "Xử lý ngay trên trình duyệt",
    heroTitle: "Biến danh sách link thành ",
    heroEm: "báo cáo chỉ số trực quan.",
    heroDesc:
      "Tự động lấy Lượt xem, Thích, Bình luận, Chia sẻ & ER% từ TikTok, Facebook, Instagram, Threads — dán link hoặc tải file Excel.",
    pulseActiveTitle: "ĐANG THU THẬP DỮ LIỆU TRỰC TIẾP",
    pulseSnapTitle: "TỔNG QUAN PHIÊN HIỆN TẠI",
    pulseIdleTitle: "SẴN SÀNG THU THẬP",
    pulseActiveDesc: "Hai luồng xử lý song song đang quét chỉ số mới nhất từ nền tảng.",
    pulseSnapDesc: (done: number, total: number) =>
      `Đã hoàn tất ${done} / ${total} đường dẫn. Có thể chỉnh sửa trực tiếp trên bảng trước khi xuất Excel.`,
    pulseIdleDesc: "Dán danh sách link công khai hoặc tải file .xlsx ở khung trên để bắt đầu.",
    coffeeTitle: "Mời mình ly cà phê ☕",
    coffeeDesc: "Quét QR MoMo / VietQR (Napas 247) ủng hộ duy trì server & proxy miễn phí.",
    qrAlt: "QR chuyển khoản MoMo / VietQR - NGUYEN XUAN LINH",
    contactTitle: "Cần thêm chức năng hoặc nâng giới hạn?",
    contactDesc: "Liên hệ qua email nếu bạn cần mở rộng nền tảng, tăng batch hoặc tích hợp riêng:",
    footerLeft: "SIGNALDESK · CÔNG CỤ PHÂN TÍCH CHỈ SỐ MẠNG XÃ HỘI",
    footerRightSuffix: "KHÔNG ĐĂNG NHẬP · KHÔNG LƯU LỊCH SỬ",
  },
} as const;

function guessPlatform(url: string) {
  const value = url.toLowerCase();
  if (value.includes("tiktok.com")) return "TikTok";
  if (value.includes("facebook.com") || value.includes("fb.watch")) return "Facebook";
  if (value.includes("instagram.com")) return "Instagram";
  if (value.includes("threads.net") || value.includes("threads.com")) return "Threads";
  return "Unknown";
}

export default function Home() {
  const [lang, setLang] = useState<Lang>("vi");
  const [rows, setRows] = useState<CrawlResultRow[]>([]);
  const [isCrawling, setIsCrawling] = useState(false);
  const t = PAGE_COPY[lang];

  const updateRow = useCallback((index: number, row: CrawlResultRow) => {
    setRows((current) => current.map((item, itemIndex) => (itemIndex === index ? row : item)));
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

  const resolvedCount = rows.filter((row) => row.status === "done" || row.status === "error").length;
  const successCount = rows.filter((row) => row.ok).length;
  const errorCount = rows.filter((row) => row.status === "error").length;
  const anyCrawling = isCrawling || rows.some((row) => row.status === "crawling");

  return (
    <div className="workbench-shell">
      {/* Full-viewport 4-Seasons Auto-Switching Animated Background (SVG + GSAP) */}
      <SeasonalScene />

      <header className="workbench-header">
        <Link className="brand-mark" href="/" aria-label="SignalDesk home">
          <span className="brand-orbit" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path
                d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span>
            <strong>
              Signal<span>Desk</span>
            </strong>
            <small>{t.brandSub}</small>
          </span>
        </Link>
        <div className="header-right">
          <div className="header-status">
            <span className="status-dot" /> {t.noAccount} <span className="header-divider" /> {t.sessionOnly}
          </div>
          <div className="lang-switch" role="group" aria-label="Language switch">
            <button
              type="button"
              className={lang === "vi" ? "lang-btn active" : "lang-btn"}
              onClick={() => setLang("vi")}
              aria-pressed={lang === "vi"}
            >
              VI
            </button>
            <button
              type="button"
              className={lang === "en" ? "lang-btn active" : "lang-btn"}
              onClick={() => setLang("en")}
              aria-pressed={lang === "en"}
            >
              EN
            </button>
          </div>
        </div>
      </header>

      <main className="workbench-main">
        {/* Compact Intro Bar */}
        <section className="compact-intro">
          <h1>
            {t.heroTitle}
            <em>{t.heroEm}</em>
          </h1>
          <p>{t.heroDesc}</p>
        </section>

        {/* Expanded Main Crawl Workspace */}
        <UrlInputPanel onStartCrawl={crawlUrls} isCrawling={isCrawling} lang={lang} />

        <CrawlBoopBot
          active={anyCrawling}
          resolvedCount={resolvedCount}
          totalCount={rows.length}
          successCount={successCount}
          errorCount={errorCount}
          lang={lang}
        />

        <section className="pulse-rail" aria-live="polite">
          <div className={anyCrawling ? "pulse-orb active" : "pulse-orb"} />
          <div className="pulse-text">
            <strong>{anyCrawling ? t.pulseActiveTitle : rows.length ? t.pulseSnapTitle : t.pulseIdleTitle}</strong>
            <span>
              {anyCrawling ? t.pulseActiveDesc : rows.length ? t.pulseSnapDesc(resolvedCount, rows.length) : t.pulseIdleDesc}
            </span>
          </div>
          <div className="pulse-count">
            {rows.length ? `${resolvedCount.toString().padStart(2, "0")} / ${rows.length.toString().padStart(2, "0")}` : "00 / 20"}
          </div>
        </section>

        <CrawlerTable
          rows={rows}
          onRowChange={updateRow}
          onRecrawlRow={retryRow}
          onClearRows={() => setRows([])}
          recrawlingIndices={
            new Set(rows.map((row, index) => (row.status === "crawling" ? index : -1)).filter((index) => index >= 0))
          }
          lang={lang}
        />

        {/* Compact Bottom Support & Contact Bar */}
        <section className="compact-support-bar" aria-label="Support and contact">
          <div className="compact-coffee">
            <div className="compact-qr-thumb">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/qr-coffee.jpg" alt={t.qrAlt} />
            </div>
            <div className="compact-coffee-text">
              <strong>{t.coffeeTitle}</strong>
              <span>{t.coffeeDesc}</span>
              <small>NGUYEN XUAN LINH · MoMo / VietQR</small>
            </div>
          </div>

          <div className="compact-contact">
            <div className="compact-contact-text">
              <strong>{t.contactTitle}</strong>
              <span>{t.contactDesc}</span>
            </div>
            <a className="compact-mail-btn" href="mailto:nxlinh2301@gmail.com">
              ✉ nxlinh2301@gmail.com
            </a>
          </div>
        </section>
      </main>

      <footer className="workbench-footer">
        <span>{t.footerLeft}</span>
        <span>{t.footerRightSuffix}</span>
      </footer>
    </div>
  );
}
