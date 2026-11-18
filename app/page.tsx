"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { api, CrawlResultRow } from "../lib/api";
import { Lang, UrlInputPanel } from "../components/UrlInputPanel";
import { CrawlerTable } from "../components/CrawlerTable";
import { CrawlBoopBot } from "../components/CrawlBoopBot";

const MAX_CONCURRENCY = 2;

const PAGE_COPY = {
  en: {
    brandSub: "PUBLIC SOCIAL DATA WORKBENCH",
    noAccount: "No account required",
    sessionOnly: "Session-only workspace",
    eyebrow: "OPEN CRAWL SURFACE / 01",
    heroPre: "Turn public links into ",
    heroEm: "usable signal.",
    heroDesc: "Collect transparent social post metrics from the open web. Paste a batch, bring a workbook, and keep every result in this browser session.",
    pulseActiveTitle: "EXTRACTION PULSE",
    pulseSnapTitle: "SESSION SNAPSHOT",
    pulseIdleTitle: "READY TO EXTRACT",
    pulseActiveDesc: "Two concurrent workers are processing your queue.",
    pulseSnapDesc: (done: number, total: number) => `${done} of ${total} URLs resolved. Results live in memory.`,
    pulseIdleDesc: "Your workspace is idle until you submit public URLs.",
    coffeeEyebrow: "BUY ME A COFFEE / SUPPORT",
    coffeeTitle: "Found this workbench useful? Buy me a coffee ☕",
    coffeeDesc: "Scan the MoMo / VietQR (Napas 247) code to help keep the crawler server and proxies free for everyone.",
    qrAlt: "MoMo / VietQR donation code - NGUYEN XUAN LINH",
    contactEyebrow: "CUSTOM FEATURES / CONTACT",
    contactTitle: "Need custom features or private integrations?",
    contactDesc: "For additional platforms, higher batch limits, custom report templates, or dedicated technical support, reach out via email:",
    footerLeft: "BUILT FOR PUBLIC DATA WORKFLOWS",
    footerRightPrefix: "CONTACT:",
    footerRightSuffix: "· NO LOGIN · NO HISTORY",
  },
  vi: {
    brandSub: "BÀN LÀM VIỆC DỮ LIỆU MẠNG XÃ HỘI",
    noAccount: "Không cần tài khoản",
    sessionOnly: "Lưu trữ trên phiên trình duyệt",
    eyebrow: "BỀ MẶT THU THẬP MỞ / 01",
    heroPre: "Biến link công khai thành ",
    heroEm: "dữ liệu có giá trị.",
    heroDesc: "Thu thập chỉ số tương tác bài viết mạng xã hội minh bạch. Dán danh sách link hoặc tải file Excel lên và xuất báo cáo ngay trong phiên làm việc.",
    pulseActiveTitle: "ĐANG THU THẬP DỮ LIỆU",
    pulseSnapTitle: "KẾT QUẢ PHIÊN HIỆN TẠI",
    pulseIdleTitle: "SẴN SÀNG THU THẬP",
    pulseActiveDesc: "Hai luồng xử lý song song đang quét danh sách link của bạn.",
    pulseSnapDesc: (done: number, total: number) => `Đã xử lý ${done} / ${total} đường dẫn. Kết quả được giữ trên bộ nhớ trình duyệt.`,
    pulseIdleDesc: "Hệ thống đang chờ bạn nhập danh sách URL công khai.",
    coffeeEyebrow: "BUY ME A COFFEE / ỦNG HỘ",
    coffeeTitle: "Thấy công cụ hữu ích? Mời mình ly cà phê nhé ☕",
    coffeeDesc: "Quét mã QR MoMo / VietQR (Napas 247) bên cạnh để ủng hộ duy trì server & proxy crawl miễn phí cho cộng đồng.",
    qrAlt: "QR chuyển khoản MoMo / VietQR - NGUYEN XUAN LINH",
    contactEyebrow: "TÍNH NĂNG RIÊNG / LIÊN HỆ",
    contactTitle: "Cần thêm tính năng hoặc tích hợp riêng?",
    contactDesc: "Nếu bạn cần mở rộng thêm nền tảng, nâng giới hạn batch, xuất báo cáo tuỳ chỉnh hoặc hỗ trợ kỹ thuật, hãy liên hệ trực tiếp qua email:",
    footerLeft: "XÂY DỰNG CHO QUY TRÌNH DỮ LIỆU CÔNG KHAI",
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
  const [rows, setRows] = useState<CrawlResultRow[]>([]);
  const [isCrawling, setIsCrawling] = useState(false);
  const t = PAGE_COPY[lang];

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

  const resolvedCount = rows.filter((row) => row.status === "done" || row.status === "error").length;
  const successCount = rows.filter((row) => row.ok).length;
  const errorCount = rows.filter((row) => row.status === "error").length;
  const anyCrawling = isCrawling || rows.some((row) => row.status === "crawling");

  return (
    <div className="workbench-shell">
      <header className="workbench-header">
        <Link className="brand-mark" href="/" aria-label="Public Social Data Workbench home">
          <span className="brand-orbit" aria-hidden="true">✦</span>
          <span><strong>signal<span>desk</span></strong><small>{t.brandSub}</small></span>
        </Link>
        <div className="header-right">
          <div className="header-status"><span className="status-dot" /> {t.noAccount} <span className="header-divider" /> {t.sessionOnly}</div>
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
        <section className="hero-copy">
          <p className="eyebrow">{t.eyebrow}</p>
          <h1>{t.heroPre}<em>{t.heroEm}</em></h1>
          <p className="hero-description">{t.heroDesc}</p>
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
          <div className={isCrawling ? "pulse-orb active" : "pulse-orb"} />
          <div>
            <strong>{isCrawling ? t.pulseActiveTitle : rows.length ? t.pulseSnapTitle : t.pulseIdleTitle}</strong>
            <span>{isCrawling ? t.pulseActiveDesc : rows.length ? t.pulseSnapDesc(resolvedCount, rows.length) : t.pulseIdleDesc}</span>
          </div>
          <div className="pulse-count">{rows.length ? `${resolvedCount.toString().padStart(2, "0")} / ${rows.length.toString().padStart(2, "0")}` : "—"}</div>
        </section>

        <CrawlerTable
          rows={rows}
          onRowChange={updateRow}
          onRecrawlRow={retryRow}
          onClearRows={() => setRows([])}
          recrawlingIndices={new Set(rows.map((row, index) => row.status === "crawling" ? index : -1).filter((index) => index >= 0))}
          lang={lang}
        />

        <section className="support-grid" aria-label="Support and feature requests">
          <div className="support-card coffee-card">
            <div className="support-copy">
              <p className="eyebrow">{t.coffeeEyebrow}</p>
              <h3>{t.coffeeTitle}</h3>
              <p>{t.coffeeDesc}</p>
              <div className="qr-owner">NGUYEN XUAN LINH · MoMo / VietQR</div>
            </div>
            <div className="qr-frame">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/qr-coffee.jpg"
                alt={t.qrAlt}
              />
            </div>
          </div>

          <div className="support-card contact-card">
            <div>
              <p className="eyebrow">{t.contactEyebrow}</p>
              <h3>{t.contactTitle}</h3>
              <p>{t.contactDesc}</p>
            </div>
            <a className="contact-mail" href="mailto:nxlinh2301@gmail.com">
              ✉ nxlinh2301@gmail.com
            </a>
          </div>
        </section>
      </main>

      <footer className="workbench-footer">
        <span>{t.footerLeft}</span>
        <span>{t.footerRightPrefix} <a href="mailto:nxlinh2301@gmail.com">NXLINH2301@GMAIL.COM</a> {t.footerRightSuffix}</span>
      </footer>
    </div>
  );
}
