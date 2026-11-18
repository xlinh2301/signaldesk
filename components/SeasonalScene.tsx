"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";

export type Season = "spring" | "summer" | "autumn" | "winter";

/**
 * Automatically determine season from calendar date (month/day):
 * - Winter (Đông): Nov 1 – Jan 31
 * - Spring (Xuân): Feb 1 – Apr 30
 * - Summer (Hạ):   May 1 – Jul 31
 * - Autumn (Thu):  Aug 1 – Oct 31
 */
export function detectCalendarSeason(date = new Date()): Season {
  const month = date.getMonth() + 1; // 1..12
  if (month === 11 || month === 12 || month === 1) return "winter";
  if (month >= 2 && month <= 4) return "spring";
  if (month >= 5 && month <= 7) return "summer";
  return "autumn";
}

interface GiftDrop {
  id: number;
  x: number;
  y: number;
  color: string;
  ribbon: string;
}

const PARTICLES = Array.from({ length: 56 }, (_, i) => ({
  id: i,
  cx: (i * 37 + 23) % 1920,
  cy: (i * 53 + 17) % 1080,
  r: 1.8 + (i % 4) * 1.2,
}));

const STARS = Array.from({ length: 65 }, (_, i) => ({
  id: i,
  cx: (i * 41 + 19) % 1920,
  cy: (i * 29 + 11) % 520,
  r: 0.9 + (i % 3) * 0.75,
}));

export function SeasonalScene() {
  const [activeSeason, setActiveSeason] = useState<Season>("winter");
  const svgRef = useRef<SVGSVGElement | null>(null);
  const flightTweenRef = useRef<gsap.core.Tween | null>(null);
  const [gifts, setGifts] = useState<GiftDrop[]>([]);
  const giftIdRef = useRef(1);

  useEffect(() => {
    setActiveSeason(detectCalendarSeason(new Date()));
  }, []);

  useEffect(() => {
    gsap.registerPlugin(MotionPathPlugin);
    const svg = svgRef.current;
    if (!svg) return;

    const ctx = gsap.context(() => {
      // 1. Main flyer group along #flight-path across the sky
      flightTweenRef.current = gsap.fromTo(
        "#santa-group",
        { opacity: 1 },
        {
          duration: activeSeason === "winter" ? 20 : 24,
          repeat: -1,
          ease: "none",
          motionPath: {
            path: "#flight-path",
            align: "#flight-path",
            alignOrigin: [0.5, 0.5],
            autoRotate: true,
          },
        }
      );

      // 2. Sleigh / flyer gentle vertical bobbing
      gsap.to("#sleigh-inner", {
        y: -10,
        rotation: -2,
        duration: 0.9,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 3. Reindeer galloping legs
      gsap.to(".reindeer-leg-a", {
        rotation: 28,
        transformOrigin: "top center",
        duration: 0.23,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });
      gsap.to(".reindeer-leg-b", {
        rotation: -28,
        transformOrigin: "top center",
        duration: 0.23,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 4. Rudolph nose glow pulse
      gsap.to("#rudolph-nose", {
        scale: 1.5,
        transformOrigin: "center center",
        duration: 0.5,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 5. Twinkling stars
      gsap.to(".twinkle-star", {
        opacity: 0.2,
        duration: 1.6,
        stagger: {
          each: 0.1,
          repeat: -1,
          yoyo: true,
        },
      });

      // 6. Full-screen seasonal particles
      gsap.utils.toArray<SVGElement>(".season-particle").forEach((el, idx) => {
        if (activeSeason === "summer") {
          gsap.to(el, {
            y: -90 - (idx % 50),
            x: (idx % 2 === 0 ? 1 : -1) * 55,
            opacity: 0.15,
            duration: 3.2 + (idx % 4),
            repeat: -1,
            yoyo: true,
            ease: "sine.inOut",
          });
        } else {
          gsap.fromTo(
            el,
            { y: -60, x: 0, rotation: 0 },
            {
              y: 1120,
              x: activeSeason === "autumn" ? 140 : activeSeason === "spring" ? 95 : 55,
              rotation: activeSeason === "winter" ? 180 : 360,
              duration: 8 + (idx % 7) * 1.6,
              delay: (idx % 10) * 0.6,
              repeat: -1,
              ease: "none",
            }
          );
        }
      });
    }, svg);

    return () => ctx.revert();
  }, [activeSeason]);

  const triggerSantaBoostAndGift = () => {
    const tween = flightTweenRef.current;
    if (tween) {
      gsap.to(tween, { timeScale: 3.2, duration: 0.4, yoyo: true, repeat: 1, ease: "power2.out" });
    }

    const groupEl = svgRef.current?.querySelector("#santa-group") as SVGGElement | null;
    let dropX = 960;
    let dropY = 160;
    if (groupEl) {
      const ctm = groupEl.getCTM();
      if (ctm) {
        dropX = Math.max(180, Math.min(1740, ctm.e));
        dropY = Math.max(70, Math.min(340, ctm.f));
      }
    }

    const palette = [
      { color: "#f43f5e", ribbon: "#fde047" },
      { color: "#8b5cf6", ribbon: "#38bdf8" },
      { color: "#10b981", ribbon: "#fef08a" },
      { color: "#f97316", ribbon: "#ffffff" },
    ];
    const pick = palette[giftIdRef.current % palette.length];
    setGifts((prev) => [
      ...prev.slice(-8),
      {
        id: giftIdRef.current++,
        x: dropX,
        y: dropY,
        color: pick.color,
        ribbon: pick.ribbon,
      },
    ]);
  };

  return (
    <div className={`fullpage-seasonal-bg season-${activeSeason}`} aria-hidden="true">
      <svg
        ref={svgRef}
        className="fullpage-seasonal-svg"
        viewBox="0 0 1920 1080"
        preserveAspectRatio="xMidYMid slice"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <radialGradient id="moonGlowFull" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={activeSeason === "autumn" ? "#fbbf24" : "#fef9c3"} stopOpacity="0.9" />
            <stop offset="40%" stopColor={activeSeason === "autumn" ? "#f59e0b" : "#fde047"} stopOpacity="0.28" />
            <stop offset="100%" stopColor="#fde047" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="auroraGlow1" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="auroraGlow2" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="flightTrailFull" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0" />
            <stop offset="50%" stopColor="#fde047" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#f472b6" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="horizonHill" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop
              offset="0%"
              stopColor={
                activeSeason === "winter"
                  ? "#16243d"
                  : activeSeason === "spring"
                  ? "#12262b"
                  : activeSeason === "summer"
                  ? "#0d1b2e"
                  : "#23171b"
              }
            />
            <stop offset="100%" stopColor="#050811" />
          </linearGradient>
        </defs>

        {/* Ambient Aurora Glows */}
        <circle cx="380" cy="240" r="460" fill="url(#auroraGlow2)" />
        <circle cx="1520" cy="280" r="480" fill="url(#auroraGlow1)" />

        {/* Twinkling Stars */}
        <g>
          {STARS.map((s) => (
            <circle
              key={s.id}
              className="twinkle-star"
              cx={s.cx}
              cy={s.cy}
              r={s.r}
              fill={activeSeason === "summer" ? "#fde047" : "#f8fafc"}
              opacity="0.75"
            />
          ))}
        </g>

        {/* Full Moon in Top-Right Sky */}
        <g className="moon-group">
          <circle cx="1640" cy="145" r="135" fill="url(#moonGlowFull)" />
          <circle cx="1640" cy="145" r="54" fill={activeSeason === "autumn" ? "#fcd34d" : "#fefce8"} />
          <circle cx="1622" cy="130" r="8" fill="rgba(202,138,4,0.15)" />
          <circle cx="1656" cy="156" r="11" fill="rgba(202,138,4,0.12)" />
        </g>

        {/* Curved Sky Flight Path for Santa & Reindeer */}
        <path
          id="flight-path"
          d="M -260 220 C 340 55, 880 245, 1380 95 C 1640 45, 1880 140, 2180 80"
          stroke="url(#flightTrailFull)"
          strokeWidth="1.5"
          strokeDasharray="7 12"
          fill="none"
        />

        {/* Dropped Christmas Gifts */}
        {gifts.map((g) => (
          <g key={g.id} className="falling-gift" transform={`translate(${g.x}, ${g.y})`}>
            <g className="gift-box-anim">
              <path d="M -14 -22 Q 0 -38 14 -22" stroke="#e2e8f0" strokeWidth="1.5" fill="none" />
              <line x1="-12" y1="-22" x2="-4" y2="-8" stroke="#cbd5e1" strokeWidth="1" />
              <line x1="12" y1="-22" x2="4" y2="-8" stroke="#cbd5e1" strokeWidth="1" />
              <rect x="-11" y="-8" width="22" height="20" rx="3" fill={g.color} />
              <rect x="-2.5" y="-8" width="5" height="20" fill={g.ribbon} />
              <rect x="-11" y="-1" width="22" height="4.5" fill={g.ribbon} />
            </g>
          </g>
        ))}

        {/* Main Flyer Group controlled by GSAP MotionPathPlugin */}
        <g
          id="santa-group"
          onClick={triggerSantaBoostAndGift}
          style={{ cursor: "pointer", pointerEvents: "auto" }}
        >
          <g id="sleigh-inner">
            {activeSeason === "winter" ? (
              <g transform="scale(1.08)">
                {/* Glowing Magic Reins */}
                <path
                  d="M -42 4 Q 18 14, 72 4 T 156 2"
                  stroke="#fde047"
                  strokeWidth="1.8"
                  strokeDasharray="4 3"
                  fill="none"
                />

                {/* SLEIGH & SANTA */}
                <g transform="translate(-95, -18)">
                  <path
                    d="M -8 42 L 66 42 Q 82 42, 86 26"
                    stroke="#facc15"
                    strokeWidth="3.5"
                    strokeLinecap="round"
                    fill="none"
                  />
                  <line x1="8" y1="30" x2="8" y2="42" stroke="#facc15" strokeWidth="3" />
                  <line x1="48" y1="30" x2="48" y2="42" stroke="#facc15" strokeWidth="3" />
                  <circle cx="8" cy="12" r="16" fill="#b91c1c" />
                  <rect x="18" y="0" width="12" height="12" rx="2" fill="#22c55e" />
                  <rect x="22" y="0" width="3" height="12" fill="#fde047" />
                  <circle cx="38" cy="14" r="14" fill="#dc2626" />
                  <circle cx="40" cy="-2" r="9" fill="#fed7aa" />
                  <path d="M 32 0 Q 40 15, 50 1" fill="#ffffff" />
                  <path d="M 31 -6 Q 40 -22, 52 -8 Z" fill="#ef4444" />
                  <rect x="30" y="-7" width="20" height="4" rx="2" fill="#ffffff" />
                  <circle cx="53" cy="-8" r="3.5" fill="#ffffff" />
                  <path
                    d="M -6 10 Q -8 32, 12 32 L 58 32 Q 72 32, 76 14 L 56 16 L 16 16 Z"
                    fill="#ef4444"
                    stroke="#fde047"
                    strokeWidth="2"
                  />
                </g>

                {/* REINDEER 1 */}
                <g transform="translate(30, -8)">
                  <g className="reindeer-leg-a" transform="translate(8, 22)">
                    <line x1="0" y1="0" x2="-6" y2="16" stroke="#92400e" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-b" transform="translate(16, 22)">
                    <line x1="0" y1="0" x2="6" y2="16" stroke="#b45309" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-b" transform="translate(34, 22)">
                    <line x1="0" y1="0" x2="-5" y2="16" stroke="#92400e" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-a" transform="translate(40, 22)">
                    <line x1="0" y1="0" x2="7" y2="16" stroke="#b45309" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <ellipse cx="24" cy="14" rx="20" ry="10" fill="#b45309" />
                  <circle cx="5" cy="11" r="4" fill="#fef3c7" />
                  <path d="M 36 12 L 46 -2 L 58 2 L 44 18 Z" fill="#b45309" />
                  <ellipse cx="54" cy="0" rx="9" ry="6" fill="#b45309" />
                  <circle cx="56" cy="-1" r="1.6" fill="#0f172a" />
                  <circle cx="63" cy="0" r="2.5" fill="#78350f" />
                  <path d="M 48 -5 L 44 -16 M 46 -11 L 40 -13 M 52 -5 L 52 -17" stroke="#fde68a" strokeWidth="2" strokeLinecap="round" />
                  <path d="M 37 14 L 45 18" stroke="#ef4444" strokeWidth="3" strokeLinecap="round" />
                </g>

                {/* REINDEER 2 — RUDOLPH */}
                <g transform="translate(115, -10)">
                  <g className="reindeer-leg-b" transform="translate(8, 22)">
                    <line x1="0" y1="0" x2="-6" y2="16" stroke="#92400e" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-a" transform="translate(16, 22)">
                    <line x1="0" y1="0" x2="6" y2="16" stroke="#b45309" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-a" transform="translate(34, 22)">
                    <line x1="0" y1="0" x2="-5" y2="16" stroke="#92400e" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <g className="reindeer-leg-b" transform="translate(40, 22)">
                    <line x1="0" y1="0" x2="7" y2="16" stroke="#b45309" strokeWidth="3" strokeLinecap="round" />
                  </g>
                  <ellipse cx="24" cy="14" rx="20" ry="10" fill="#d97706" />
                  <circle cx="5" cy="11" r="4" fill="#fef3c7" />
                  <path d="M 36 12 L 46 -2 L 58 2 L 44 18 Z" fill="#d97706" />
                  <ellipse cx="54" cy="0" rx="9" ry="6" fill="#d97706" />
                  <circle cx="56" cy="-1" r="1.6" fill="#0f172a" />
                  <path d="M 48 -5 L 44 -16 M 46 -11 L 40 -13 M 52 -5 L 52 -17" stroke="#fde68a" strokeWidth="2" strokeLinecap="round" />
                  <path d="M 37 14 L 45 18" stroke="#22c55e" strokeWidth="3" strokeLinecap="round" />
                  <circle id="rudolph-nose" cx="64" cy="0" r="4.5" fill="#ef4444" />
                  <circle cx="64" cy="0" r="10" fill="rgba(239, 68, 68, 0.42)" />
                </g>
              </g>
            ) : activeSeason === "spring" ? (
              <g>
                {[
                  { x: 0, y: 0, s: 1.15 },
                  { x: 55, y: -18, s: 0.9 },
                  { x: -48, y: 14, s: 0.8 },
                ].map((b, i) => (
                  <g key={i} transform={`translate(${b.x}, ${b.y}) scale(${b.s})`}>
                    <path d="M -18 -12 Q 0 4, 18 0 Q 2 -2, -18 -12 Z" fill="#f472b6" />
                    <path d="M -12 10 Q 2 2, 22 0 Q 4 8, -12 10 Z" fill="#38bdf8" />
                    <circle cx="14" cy="0" r="3" fill="#fef08a" />
                  </g>
                ))}
              </g>
            ) : activeSeason === "summer" ? (
              <g>
                <path d="M -85 0 L 22 -8 L 22 8 Z" fill="url(#flightTrailFull)" opacity="0.8" />
                <circle cx="26" cy="0" r="8" fill="#22d3ee" />
                <circle cx="26" cy="0" r="18" fill="rgba(34, 211, 238, 0.32)" />
              </g>
            ) : (
              <g>
                {[
                  { x: 0, y: 0, s: 1.05 },
                  { x: 64, y: -16, s: 0.85 },
                  { x: -56, y: 12, s: 0.9 },
                ].map((l, i) => (
                  <g key={i} transform={`translate(${l.x}, ${l.y}) scale(${l.s})`}>
                    <rect x="-12" y="-18" width="24" height="30" rx="10" fill="#f97316" opacity="0.92" />
                    <circle cx="0" cy="6" r="5" fill="#fef08a" />
                    <circle cx="0" cy="6" r="13" fill="rgba(254, 240, 138, 0.35)" />
                  </g>
                ))}
              </g>
            )}
          </g>
        </g>

        {/* Bottom Horizon: Snowy Hills, Cozy Lit Houses & Pine Forest */}
        <path
          d="M 0 960 Q 420 885, 960 945 T 1920 915 L 1920 1080 L 0 1080 Z"
          fill="url(#horizonHill)"
          opacity="0.95"
        />

        {/* Cozy Village Houses on Horizon */}
        <g transform="translate(180, 885)">
          <polygon points="0,38 32,8 64,38" fill={activeSeason === "winter" ? "#e2e8f0" : "#334155"} />
          <rect x="8" y="38" width="48" height="40" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="16" y="47" width="11" height="13" rx="1.5" fill="#fde047" />
          <rect x="36" y="47" width="11" height="13" rx="1.5" fill="#fde047" />
        </g>
        <g transform="translate(275, 872)">
          <polygon points="0,44 40,6 80,44" fill={activeSeason === "winter" ? "#f1f5f9" : "#334155"} />
          <rect x="10" y="44" width="60" height="48" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="20" y="55" width="13" height="15" rx="2" fill="#f59e0b" />
          <rect x="44" y="55" width="13" height="15" rx="2" fill="#fde047" />
        </g>
        <g transform="translate(1540, 880)">
          <polygon points="0,38 32,8 64,38" fill={activeSeason === "winter" ? "#e2e8f0" : "#334155"} />
          <rect x="8" y="38" width="48" height="40" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="16" y="47" width="11" height="13" rx="1.5" fill="#fde047" />
          <rect x="36" y="47" width="11" height="13" rx="1.5" fill="#f59e0b" />
        </g>

        {/* Pine Trees along Horizon */}
        {[95, 135, 380, 430, 1440, 1490, 1650, 1710, 1780].map((tx, idx) => (
          <g key={tx} transform={`translate(${tx}, ${890 + (idx % 3) * 10})`}>
            <polygon
              points="20,0 0,36 40,36"
              fill={activeSeason === "winter" ? "#1e3a5f" : activeSeason === "autumn" ? "#7c2d12" : "#064e3b"}
            />
            <polygon
              points="20,16 -5,54 45,54"
              fill={activeSeason === "winter" ? "#172554" : activeSeason === "autumn" ? "#9a3412" : "#065f46"}
            />
            {activeSeason === "winter" && (
              <polygon points="20,0 9,18 31,18" fill="#e2e8f0" opacity="0.88" />
            )}
          </g>
        ))}

        {/* Full-screen Falling Snow / Sakura Petals / Fireflies / Autumn Leaves */}
        <g>
          {PARTICLES.map((p) => (
            <g key={p.id} className="season-particle" transform={`translate(${p.cx}, ${p.cy})`}>
              {activeSeason === "winter" ? (
                <circle r={p.r} fill="#f8fafc" opacity="0.82" />
              ) : activeSeason === "spring" ? (
                <ellipse rx={p.r * 1.5} ry={p.r * 0.9} fill="#f9a8d4" opacity="0.82" />
              ) : activeSeason === "summer" ? (
                <circle r={p.r * 1.1} fill="#fde047" opacity="0.88" />
              ) : (
                <polygon
                  points={`0,-${p.r * 1.8} ${p.r * 1.5},0 0,${p.r * 1.8} -${p.r * 1.5},0`}
                  fill="#fb923c"
                  opacity="0.85"
                />
              )}
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}
