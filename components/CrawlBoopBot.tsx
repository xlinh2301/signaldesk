"use client";

import { createElement, useEffect, useRef, useState } from "react";
import type { Lang } from "./UrlInputPanel";

interface BoopFaceElement extends HTMLElement {
  play: (action: string) => Promise<void>;
  startWaiting: (opts?: { variant?: "spin" | "wrap" | "wave" }) => void;
  stopWaiting: () => void;
  reset: () => void;
}

interface Props {
  active: boolean;
  resolvedCount: number;
  totalCount: number;
  successCount: number;
  errorCount: number;
  lang: Lang;
}

const BOT_COPY = {
  vi: {
    scanning: "BoopBot đang săm soi từng link cho bạn…",
    progress: (done: number, total: number) => `Đã gặt được ${done}/${total} link · chạm vào mặt mình thử xem!`,
    doneOk: "Xong rồi nè! Thu thập dữ liệu hoàn tất ✨",
    doneErr: "Đã quét xong nhưng có vài link bị lỗi rồi!",
  },
  en: {
    scanning: "BoopBot is inspecting your links…",
    progress: (done: number, total: number) => `Captured ${done}/${total} URLs · boop my face while waiting!`,
    doneOk: "All done! Metrics captured ✨",
    doneErr: "Finished scanning, some links need attention!",
  },
} as const;

export function CrawlBoopBot({
  active,
  resolvedCount,
  totalCount,
  successCount,
  errorCount,
  lang,
}: Props) {
  const faceRef = useRef<BoopFaceElement | null>(null);
  const [visible, setVisible] = useState(false);
  const [phase, setPhase] = useState<"crawling" | "done-ok" | "done-err">("crawling");
  const prevResolved = useRef(0);
  const prevActive = useRef(false);
  const t = BOT_COPY[lang];

  useEffect(() => {
    import("boopface/lite").catch(() => {});
  }, []);

  useEffect(() => {
    let hideTimer: ReturnType<typeof setTimeout> | undefined;
    let cycleTimer: ReturnType<typeof setInterval> | undefined;

    if (active) {
      setVisible(true);
      setPhase("crawling");
      prevActive.current = true;

      const startTimer = setTimeout(() => {
        const bot = faceRef.current;
        if (!bot) return;
        try {
          bot.startWaiting?.({ variant: "spin" });
        } catch {}
      }, 120);

      const variants: Array<"spin" | "wave" | "wrap"> = ["spin", "wave", "wrap"];
      let idx = 0;
      cycleTimer = setInterval(() => {
        const bot = faceRef.current;
        if (!bot) return;
        try {
          idx = (idx + 1) % variants.length;
          if (idx === 1) {
            bot.play?.("inspect")?.finally(() => {
              if (prevActive.current) bot.startWaiting?.({ variant: variants[idx] });
            });
          } else {
            bot.startWaiting?.({ variant: variants[idx] });
          }
        } catch {}
      }, 3200);

      return () => {
        clearTimeout(startTimer);
        clearInterval(cycleTimer);
      };
    }

    if (prevActive.current && !active) {
      prevActive.current = false;
      const allFailed = totalCount > 0 && successCount === 0 && errorCount > 0;
      setPhase(allFailed ? "done-err" : "done-ok");

      const bot = faceRef.current;
      if (bot) {
        try {
          bot.stopWaiting?.();
          bot.play?.(allFailed ? "failure" : "success");
        } catch {}
      }

      hideTimer = setTimeout(() => {
        setVisible(false);
      }, 3200);
    }

    return () => {
      if (hideTimer) clearTimeout(hideTimer);
      if (cycleTimer) clearInterval(cycleTimer);
    };
  }, [active, totalCount, successCount, errorCount]);

  useEffect(() => {
    if (!active) {
      prevResolved.current = resolvedCount;
      return;
    }
    if (resolvedCount > prevResolved.current) {
      prevResolved.current = resolvedCount;
      const bot = faceRef.current;
      if (bot) {
        try {
          bot.play?.("affirm")?.finally(() => {
            if (prevActive.current) bot.startWaiting?.({ variant: "spin" });
          });
        } catch {}
      }
    }
  }, [active, resolvedCount]);

  if (!visible) return null;

  return (
    <div className={`boop-crawler-popup ${active ? "is-active" : "is-finishing"}`} role="status" aria-live="polite">
      <div className="boop-avatar-stage">
        {createElement("boop-face", {
          ref: faceRef,
          size: "96",
          color: "#090a0f",
          "auto-sleep": "0",
          motion: "full",
        })}
      </div>
      <div className="boop-speech">
        <strong>
          {phase === "crawling"
            ? t.scanning
            : phase === "done-ok"
            ? t.doneOk
            : t.doneErr}
        </strong>
        <span>{t.progress(resolvedCount, totalCount || 1)}</span>
      </div>
    </div>
  );
}
