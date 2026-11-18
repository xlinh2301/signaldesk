"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { api, CrawlResultRow } from "../lib/api";
import { Lang, UrlInputPanel } from "../components/UrlInputPanel";
import { CrawlerTable } from "../components/CrawlerTable";
import { CrawlBoopBot } from "../components/CrawlBoopBot";
import { SeasonalScene, SeasonMode } from "../components/SeasonalScene";

const MAX_CONCURRENCY = 2;

const PAGE_COPY = {
  en: {
    brandSub: "SOCIAL DATA WORKBENCH",
    noAccount: "No login required",
    sessionOnly: "Instant browser session",
    eyebrow: "REAL-TIME SOCIAL METRICS ENGINE",
    heroPre: "Turn social links into ",
    heroEm: "actionable metrics.",
    heroDesc:
      "Extract views, likes, comments, shares, and engagement rate (ER%) from TikTok, Facebook, Instagram, and Threads. Paste links or drop an Excel file to export clean reports in seconds.",
    statPlatforms: "4 Platforms",
    statBatch: "20 Links / Batch",
    statExport: "1-Click XLSX Export",
    pulseActiveTitle: "LIVE EXTRACTION IN PROGRESS",
    pulseSnapTitle: "SESSION SNAPSHOT",
    pulseIdleTitle: "READY TO EXTRACT",
    pulseActiveDesc: "Two parallel workers are fetching live metrics from social platforms.",
    pulseSnapDesc: (done: number, total: number) =>
      `Resolved ${done} of ${total} URLs. Edit any cell inline before exporting to Excel.`,
    pulseIdleDesc: "Paste public URLs or upload an .xlsx file above to start crawling.",
    coffeeEyebrow: "BUY ME A COFFEE · SUPPORT",
    coffeeTitle: "Found SignalDesk helpful? Buy me a coffee ☕",
    coffeeDesc:
      "Scan the MoMo / VietQR (Napas 247) code to help keep the crawler server and residential proxies running free for the community.",
    qrAlt: "MoMo / VietQR donation code - NGUYEN XUAN LINH",
    contactEyebrow: "CUSTOM FEATURES · CONTACT",
    contactTitle: "Need custom features or private API integration?",
    contactDesc:
      "If you need higher batch limits, additional platforms, automated scheduled reports, or dedicated support, reach out directly via email:",
    footerLeft: "SIGNALDESK · PUBLIC SOCIAL ANALYTICS WORKBENCH",
    footerRightPrefix: "CONTACT:",
    footerRightSuffix: "· NO LOGIN · NO DATABASE HISTORY",
  },
  vi: {
    brandSub: "CÔNG CỤ THU THẬP DỮ LIỆU MXH",
    noAccount: "Không cần đăng nhập",
    sessionOnly: "Xử lý ngay trên trình duyệt",
    eyebrow: "HỆ THỐNG TRÍCH XUẤT CHỈ SỐ MẠNG XÃ HỘI",
    heroPre: "Biến danh sách link thành ",
    heroEm: "báo cáo chỉ số trực quan.",
    heroDesc:
      "Tự động lấy Lượt xem, Thích, Bình luận, Chia sẻ và Tỷ lệ tương tác (ER%) từ TikTok, Facebook, Instagram và Threads. Dán link trực tiếp hoặc tải file Excel lên để xuất báo cáo chỉ trong vài giây.",
    statPlatforms: "4 Nền tảng MXH",
    statBatch: "20 Link / Lượt quét",
    statExport: "Xuất chuẩn file XLSX",
    pulseActiveTitle: "ĐANG THU THẬP DỮ LIỆU TRỰC TIẾP",
    pulseSnapTitle: "TỔNG QUAN PHIÊN HIỆN TẠI",
    pulseIdleTitle: "SẴN SÀNG THU THẬP",
    pulseActiveDesc: "Hai luồng xử lý song song đang quét chỉ số mới nhất từ nền tảng.",
    pulseSnapDesc: (done: number, total: number) =>
      `Đã hoàn tất ${done} / ${total} đường dẫn. Bạn có thể sửa trực tiếp trên bảng trước khi xuất Excel.`,
    pulseIdleDesc: "Dán danh sách link công khai hoặc tải file .xlsx ở khung trên để bắt đầu.",
    coffeeEyebrow: "BUY ME A COFFEE · ỦNG HỘ",
    coffeeTitle: "Thấy công cụ hữu ích? Mời mình ly cà phê nhé ☕",
    coffeeDesc:
      "Quét mã QR MoMo / VietQR (Napas 247) bên cạnh để ủng hộ duy trì server & proxy crawl miễn phí cho cộng đồng.",
    qrAlt: "QR chuyển khoản MoMo / VietQR - NGUYEN XUAN LINH",
    contactEyebrow: "TÍNH NĂNG RIÊNG · LIÊN HỆ",
    contactTitle: "Cần thêm tính năng hoặc tích hợp hệ thống riêng?",
    contactDesc:
      "Nếu bạn cần mở rộng thêm nền tảng, nâng giới hạn số lượng link mỗi batch, tuỳ chỉnh mẫu báo cáo Excel hoặc hỗ trợ kỹ thuật, hãy liên hệ qua email:",
    footerLeft: "SIGNALDESK · CÔNG CỤ PHÂN TÍCH CHỈ SỐ MẠNG XÃ HỘI",
    footerRightPrefix: "LIÊN HỆ:",
    footerRightSuffix: "· KHÔNG ĐĂNG NHẬP · KHÔNG LƯU LỊCH SỬ",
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
  const [seasonMode, setSeasonMode] = useState<SeasonMode>("auto");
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
      {/* SVGator-inspired Animated Ambient Vector Background */}
      <div className="ambient-svg-stage" aria-hidden="true">
        <svg className="ambient-svg" viewBox="0 0 1440 900" fill="none" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <radialGradient id="glowViolet" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="glowCyan" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.24" />
              <stop offset="100%" stopColor="#06b6d4" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="waveGrad1" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#6366f1" stopOpacity="0" />
              <stop offset="50%" stopColor="#a855f7" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#06b6d4" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="waveGrad2" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#06b6d4" stopOpacity="0" />
              <stop offset="50%" stopColor="#22d3ee" stopOpacity="0.35" />
              <stop offset="100%" stopColor="#6366f1" stopOpacity="0" />
            </linearGradient>
          </defs>

          <circle className="svg-orb orb-1" cx="260" cy="200" r="320" fill="url(#glowViolet)" />
          <circle className="svg-orb orb-2" cx="1160" cy="280" r="360" fill="url(#glowCyan)" />

          <path
            className="svg-signal-path path-1"
            d="M-100 320 C 320 140, 720 480, 1540 220"
            stroke="url(#waveGrad1)"
            strokeWidth="2"
            strokeDasharray="12 10"
          />
          <path
            className="svg-signal-path path-2"
            d="M-100 440 C 420 560, 880 180, 1540 380"
            stroke="url(#waveGrad2)"
            strokeWidth="1.5"
            strokeDasharray="8 14"
          />

          <g className="svg-floating-rings" opacity="0.35">
            <circle className="svg-ring ring-outer" cx="1140" cy="210" r="88" stroke="#6366f1" strokeWidth="1.2" strokeDasharray="6 8" />
            <circle className="svg-ring ring-inner" cx="1140" cy="210" r="54" stroke="#22d3ee" strokeWidth="1.5" strokeDasharray="18 10" />
            <circle cx="1140" cy="210" r="6" fill="#22d3ee" />
          </g>
        </svg>
      </div>

      <header className="workbench-header">
        <Link className="brand-mark" href="/" aria-label="SignalDesk home">
          <span className="brand-orbit" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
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
        <SeasonalScene mode={seasonMode} onModeChange={setSeasonMode} lang={lang} />

        <section className="hero-section">
          <div className="hero-copy">
            <div className="eyebrow-pill">
              <span className="eyebrow-pulse" />
              <span>{t.eyebrow}</span>
            </div>
            <h1>
              {t.heroPre}
              <em>{t.heroEm}</em>
            </h1>
            <p className="hero-description">{t.heroDesc}</p>

            <div className="hero-badges">
              <span className="hero-badge">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                  <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" />
                  <path d="M8 12L11 15L16 9" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                {t.statPlatforms}
              </span>
              <span className="hero-badge">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                  <path d="M13 2L3 14H12L11 22L21 10H12L13 2Z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
                </svg>
                {t.statBatch}
              </span>
              <span className="hero-badge">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                  <path d="M12 3V15M12 15L7 10M12 15L17 10M4 19H20" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                {t.statExport}
              </span>
            </div>
          </div>
        </section>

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

        <section className="support-grid" aria-label="Support and feature requests">
          <div className="support-card coffee-card">
            <div className="support-copy">
              <p className="eyebrow">{t.coffeeEyebrow}</p>
              <h3>{t.coffeeTitle}</h3>
              <p>{t.coffeeDesc}</p>
              <div className="qr-owner">NGUYEN XUAN LINH · MoMo / VietQR (Napas 247)</div>
            </div>
            <div className="qr-frame">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/qr-coffee.jpg" alt={t.qrAlt} />
            </div>
          </div>

          <div className="support-card contact-card">
            <div>
              <p className="eyebrow">{t.contactEyebrow}</p>
              <h3>{t.contactTitle}</h3>
              <p>{t.contactDesc}</p>
            </div>
            <a className="contact-mail" href="mailto:nxlinh2301@gmail.com">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <rect x="3" y="5" width="18" height="14" rx="3" stroke="currentColor" strokeWidth="1.8" />
                <path d="M4 7L12 13L20 7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              </svg>
              nxlinh2301@gmail.com
            </a>
          </div>
        </section>
      </main>

      <footer className="workbench-footer">
        <span>{t.footerLeft}</span>
        <span>
          {t.footerRightPrefix} <a href="mailto:nxlinh2301@gmail.com">nxlinh2301@gmail.com</a> {t.footerRightSuffix}
        </span>
      </footer>
    </div>
  );
}
