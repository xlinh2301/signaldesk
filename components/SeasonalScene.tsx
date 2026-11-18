"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import type { Lang } from "./UrlInputPanel";

export type Season = "spring" | "summer" | "autumn" | "winter";
export type SeasonMode = "auto" | Season;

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

interface Props {
  mode: SeasonMode;
  onModeChange: (mode: SeasonMode) => void;
  lang: Lang;
}

const SEASON_LABELS = {
  vi: {
    auto: "Tự động theo lịch",
    spring: "Xuân 🌸",
    summer: "Hạ ☀️",
    autumn: "Thu 🍂",
    winter: "Đông 🎄",
    winterHint: "Click vào đoàn xe Ông già Noel để tăng tốc & thả hộp quà Giáng sinh! 🎁",
    springHint: "Mùa Xuân: Chim én bay lượn & cánh hoa đào rơi trong gió xuân 🌸",
    summerHint: "Mùa Hạ: Đêm sao băng, đom đóm phát sáng & sóng biển rì rào 🌊",
    autumnHint: "Mùa Thu: Trăng rằm thu hoạch, đèn trời & lá phong vàng rơi 🍁",
    dropBtn: "Thả quà Noel 🎁",
  },
  en: {
    auto: "Auto Calendar",
    spring: "Spring 🌸",
    summer: "Summer ☀️",
    autumn: "Autumn 🍂",
    winter: "Winter 🎄",
    winterHint: "Click Santa's sleigh to boost speed & drop Christmas gifts! 🎁",
    springHint: "Spring: Swallows gliding across drifting cherry blossom petals 🌸",
    summerHint: "Summer: Starry ocean night, glowing fireflies & shooting comets 🌊",
    autumnHint: "Autumn: Harvest moon, floating lanterns & golden maple leaves 🍁",
    dropBtn: "Drop Gift 🎁",
  },
} as const;

const PARTICLES = Array.from({ length: 34 }, (_, i) => ({
  id: i,
  cx: (i * 43 + 29) % 1440,
  cy: (i * 67 + 13) % 420,
  r: 2 + (i % 4) * 1.3,
  delay: (i % 9) * 0.6,
  dur: 5 + (i % 6) * 1.4,
}));

const STARS = Array.from({ length: 42 }, (_, i) => ({
  id: i,
  cx: (i * 37 + 19) % 1440,
  cy: (i * 23 + 15) % 250,
  r: 1 + (i % 3) * 0.8,
}));

export function SeasonalScene({ mode, onModeChange, lang }: Props) {
  const calendarSeason = detectCalendarSeason();
  const activeSeason: Season = mode === "auto" ? calendarSeason : mode;
  const svgRef = useRef<SVGSVGElement | null>(null);
  const flightTweenRef = useRef<gsap.core.Tween | null>(null);
  const [gifts, setGifts] = useState<GiftDrop[]>([]);
  const giftIdRef = useRef(1);
  const t = SEASON_LABELS[lang];

  useEffect(() => {
    gsap.registerPlugin(MotionPathPlugin);
    const svg = svgRef.current;
    if (!svg) return;

    const ctx = gsap.context(() => {
      // 1. Main flyer group along #flight-path
      flightTweenRef.current = gsap.fromTo(
        "#santa-group",
        { opacity: 1 },
        {
          duration: activeSeason === "winter" ? 15 : 18,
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
        y: -9,
        rotation: -2,
        duration: 0.85,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 3. Reindeer galloping legs
      gsap.to(".reindeer-leg-a", {
        rotation: 26,
        transformOrigin: "top center",
        duration: 0.24,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });
      gsap.to(".reindeer-leg-b", {
        rotation: -26,
        transformOrigin: "top center",
        duration: 0.24,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 4. Rudolph nose glow pulse
      gsap.to("#rudolph-nose", {
        scale: 1.45,
        transformOrigin: "center center",
        duration: 0.55,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });

      // 5. Twinkling stars
      gsap.to(".twinkle-star", {
        opacity: 0.25,
        duration: 1.4,
        stagger: {
          each: 0.12,
          repeat: -1,
          yoyo: true,
        },
      });

      // 6. Seasonal particles (Snow / Petals / Fireflies / Autumn Leaves)
      gsap.utils.toArray<SVGElement>(".season-particle").forEach((el, idx) => {
        if (activeSeason === "summer") {
          // Fireflies floating up and glowing
          gsap.to(el, {
            y: -60 - (idx % 40),
            x: ((idx % 2 === 0 ? 1 : -1) * 40),
            opacity: 0.2,
            duration: 2.8 + (idx % 4),
            repeat: -1,
            yoyo: true,
            ease: "sine.inOut",
          });
        } else {
          // Falling snow, sakura petals, or autumn maple leaves
          gsap.fromTo(
            el,
            { y: -40, x: 0, rotation: 0 },
            {
              y: 440,
              x: activeSeason === "autumn" ? 90 : activeSeason === "spring" ? 65 : 35,
              rotation: activeSeason === "winter" ? 180 : 360,
              duration: 5.5 + (idx % 6) * 1.3,
              delay: (idx % 8) * 0.5,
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
      gsap.to(tween, { timeScale: 3.2, duration: 0.35, yoyo: true, repeat: 1, ease: "power2.out" });
    }

    // Read current #santa-group position in SVG coordinates or spawn near center-top
    const groupEl = svgRef.current?.querySelector("#santa-group") as SVGGElement | null;
    let dropX = 680;
    let dropY = 150;
    if (groupEl) {
      const ctm = groupEl.getCTM();
      if (ctm) {
        dropX = Math.max(160, Math.min(1280, ctm.e));
        dropY = Math.max(80, Math.min(280, ctm.f));
      }
    }

    const palette = [
      { color: "#f43f5e", ribbon: "#fde047" },
      { color: "#8b5cf6", ribbon: "#38bdf8" },
      { color: "#10b981", ribbon: "#fef08a" },
      { color: "#f97316", ribbon: "#ffffff" },
    ];
    const pick = palette[giftIdRef.current % palette.length];
    const newGift: GiftDrop = {
      id: giftIdRef.current++,
      x: dropX,
      y: dropY,
      color: pick.color,
      ribbon: pick.ribbon,
    };

    setGifts((prev) => [...prev.slice(-8), newGift]);
  };

  return (
    <div className={`seasonal-stage season-${activeSeason}`}>
      <div className="seasonal-controls">
        <div className="season-pills" role="group" aria-label="4 Seasons Switcher">
          <button
            type="button"
            className={mode === "auto" ? "season-pill active" : "season-pill"}
            onClick={() => onModeChange("auto")}
          >
            {t.auto} ({t[calendarSeason]})
          </button>
          {(["spring", "summer", "autumn", "winter"] as Season[]).map((s) => (
            <button
              key={s}
              type="button"
              className={mode === s ? "season-pill active" : "season-pill"}
              onClick={() => onModeChange(s)}
            >
              {t[s]}
            </button>
          ))}
        </div>

        <div className="seasonal-hint">
          <span>
            {activeSeason === "winter"
              ? t.winterHint
              : activeSeason === "spring"
              ? t.springHint
              : activeSeason === "summer"
              ? t.summerHint
              : t.autumnHint}
          </span>
          {activeSeason === "winter" && (
            <button type="button" className="gift-drop-btn" onClick={triggerSantaBoostAndGift}>
              {t.dropBtn}
            </button>
          )}
        </div>
      </div>

      <svg
        ref={svgRef}
        className="seasonal-canvas"
        viewBox="0 0 1440 390"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <radialGradient id="moonGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={activeSeason === "autumn" ? "#fbbf24" : "#fef9c3"} stopOpacity="0.95" />
            <stop offset="45%" stopColor={activeSeason === "autumn" ? "#f59e0b" : "#fde047"} stopOpacity="0.35" />
            <stop offset="100%" stopColor="#fde047" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="flightTrailGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0" />
            <stop offset="50%" stopColor="#fde047" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#f472b6" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="snowHill1" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor={activeSeason === "winter" ? "#1e293b" : activeSeason === "spring" ? "#132a2e" : activeSeason === "summer" ? "#0f172a" : "#271a1c"} />
            <stop offset="100%" stopColor="#070912" />
          </linearGradient>
        </defs>

        {/* Stars in the night sky */}
        <g>
          {STARS.map((s) => (
            <circle
              key={s.id}
              className="twinkle-star"
              cx={s.cx}
              cy={s.cy}
              r={s.r}
              fill={activeSeason === "summer" ? "#fde047" : "#f8fafc"}
              opacity="0.8"
            />
          ))}
        </g>

        {/* Glowing Moon */}
        <g className="moon-group">
          <circle cx="1180" cy="110" r="95" fill="url(#moonGlow)" />
          <circle
            cx="1180"
            cy="110"
            r="42"
            fill={activeSeason === "autumn" ? "#fcd34d" : "#fefce8"}
          />
          <circle cx="1166" cy="98" r="6" fill="rgba(202,138,4,0.16)" />
          <circle cx="1192" cy="118" r="9" fill="rgba(202,138,4,0.13)" />
        </g>

        {/* Curved Flight Path for GSAP MotionPathPlugin */}
        <path
          id="flight-path"
          d="M -220 210 C 260 65, 680 240, 1080 95 C 1280 45, 1460 130, 1680 85"
          stroke="url(#flightTrailGrad)"
          strokeWidth="1.5"
          strokeDasharray="6 10"
          fill="none"
        />

        {/* Distant Hills, Pine Trees & Cozy Village Silhouettes */}
        <path
          d="M0 325 Q 320 265, 720 315 T 1440 295 L 1440 390 L 0 390 Z"
          fill="url(#snowHill1)"
          opacity="0.92"
        />

        {/* Village Houses & Warm Lit Windows */}
        <g transform="translate(140, 265)">
          <polygon points="0,35 28,8 56,35" fill={activeSeason === "winter" ? "#e2e8f0" : "#334155"} />
          <rect x="6" y="35" width="44" height="36" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="14" y="43" width="10" height="12" rx="1.5" fill="#fde047" />
          <rect x="31" y="43" width="10" height="12" rx="1.5" fill="#fde047" />
        </g>
        <g transform="translate(225, 252)">
          <polygon points="0,42 36,6 72,42" fill={activeSeason === "winter" ? "#f1f5f9" : "#334155"} />
          <rect x="8" y="42" width="56" height="44" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="18" y="52" width="12" height="14" rx="2" fill="#f59e0b" />
          <rect x="40" y="52" width="12" height="14" rx="2" fill="#fde047" />
        </g>
        <g transform="translate(1040, 260)">
          <polygon points="0,38 32,8 64,38" fill={activeSeason === "winter" ? "#e2e8f0" : "#334155"} />
          <rect x="8" y="38" width="48" height="38" fill="#0f172a" stroke="#334155" strokeWidth="1" />
          <rect x="16" y="46" width="11" height="12" rx="1.5" fill="#fde047" />
          <rect x="35" y="46" width="11" height="12" rx="1.5" fill="#f59e0b" />
        </g>

        {/* Pine Trees */}
        {[75, 110, 320, 360, 960, 1005, 1290, 1340].map((tx, idx) => (
          <g key={tx} transform={`translate(${tx}, ${268 + (idx % 3) * 8})`}>
            <polygon
              points="18,0 0,32 36,32"
              fill={activeSeason === "winter" ? "#1e3a5f" : activeSeason === "autumn" ? "#7c2d12" : "#064e3b"}
            />
            <polygon
              points="18,14 -4,48 40,48"
              fill={activeSeason === "winter" ? "#172554" : activeSeason === "autumn" ? "#9a3412" : "#065f46"}
            />
            {activeSeason === "winter" && (
              <polygon points="18,0 8,16 28,16" fill="#e2e8f0" opacity="0.85" />
            )}
          </g>
        ))}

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
          style={{ cursor: "pointer" }}
        >
          <g id="sleigh-inner">
            {activeSeason === "winter" ? (
              /* SANTA SLEIGH + 2 REINDEER (2D Cute Detailed Vector) */
              <g transform="scale(0.95)">
                {/* Glowing Magic Reins */}
                <path
                  d="M -42 4 Q 18 14, 72 4 T 156 2"
                  stroke="#fde047"
                  strokeWidth="1.8"
                  strokeDasharray="4 3"
                  fill="none"
                />

                {/* SLEIGH & SANTA (Back left of the group) */}
                <g transform="translate(-95, -18)">
                  {/* Sleigh Runners (Golden curved blades) */}
                  <path
                    d="M -8 42 L 66 42 Q 82 42, 86 26"
                    stroke="#facc15"
                    strokeWidth="3.5"
                    strokeLinecap="round"
                    fill="none"
                  />
                  <line x1="8" y1="30" x2="8" y2="42" stroke="#facc15" strokeWidth="3" />
                  <line x1="48" y1="30" x2="48" y2="42" stroke="#facc15" strokeWidth="3" />

                  {/* Gift Sack on the back */}
                  <circle cx="8" cy="12" r="16" fill="#b91c1c" />
                  <rect x="18" y="0" width="12" height="12" rx="2" fill="#22c55e" />
                  <rect x="22" y="0" width="3" height="12" fill="#fde047" />

                  {/* Santa Clause Body & Hat */}
                  <circle cx="38" cy="14" r="14" fill="#dc2626" />
                  {/* Santa Head & Beard */}
                  <circle cx="40" cy="-2" r="9" fill="#fed7aa" />
                  <path d="M 32 0 Q 40 15, 50 1" fill="#ffffff" />
                  {/* Santa Hat */}
                  <path d="M 31 -6 Q 40 -22, 52 -8 Z" fill="#ef4444" />
                  <rect x="30" y="-7" width="20" height="4" rx="2" fill="#ffffff" />
                  <circle cx="53" cy="-8" r="3.5" fill="#ffffff" />

                  {/* Red Sleigh Body */}
                  <path
                    d="M -6 10 Q -8 32, 12 32 L 58 32 Q 72 32, 76 14 L 56 16 L 16 16 Z"
                    fill="#ef4444"
                    stroke="#fde047"
                    strokeWidth="2"
                  />
                </g>

                {/* REINDEER 1 (Middle) */}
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
                  {/* Body, Neck, Head, Antlers */}
                  <ellipse cx="24" cy="14" rx="20" ry="10" fill="#b45309" />
                  <circle cx="5" cy="11" r="4" fill="#fef3c7" />
                  <path d="M 36 12 L 46 -2 L 58 2 L 44 18 Z" fill="#b45309" />
                  <ellipse cx="54" cy="0" rx="9" ry="6" fill="#b45309" />
                  <circle cx="56" cy="-1" r="1.6" fill="#0f172a" />
                  <circle cx="63" cy="0" r="2.5" fill="#78350f" />
                  {/* Antlers */}
                  <path d="M 48 -5 L 44 -16 M 46 -11 L 40 -13 M 52 -5 L 52 -17" stroke="#fde68a" strokeWidth="2" strokeLinecap="round" />
                  {/* Collar */}
                  <path d="M 37 14 L 45 18" stroke="#ef4444" strokeWidth="3" strokeLinecap="round" />
                </g>

                {/* REINDEER 2 — RUDOLPH (Lead Reindeer with Glowing Red Nose) */}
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
                  {/* Rudolph Glowing Red Nose */}
                  <circle id="rudolph-nose" cx="64" cy="0" r="4.2" fill="#ef4444" />
                  <circle cx="64" cy="0" r="9" fill="rgba(239, 68, 68, 0.4)" />
                </g>
              </g>
            ) : activeSeason === "spring" ? (
              /* SPRING: Flock of Swallows (Chim Én Mùa Xuân) */
              <g>
                {[
                  { x: 0, y: 0, s: 1.1 },
                  { x: 55, y: -18, s: 0.85 },
                  { x: -48, y: 14, s: 0.75 },
                ].map((b, i) => (
                  <g key={i} transform={`translate(${b.x}, ${b.y}) scale(${b.s})`}>
                    <path
                      d="M -18 -12 Q 0 4, 18 0 Q 2 -2, -18 -12 Z"
                      fill="#f472b6"
                    />
                    <path
                      d="M -12 10 Q 2 2, 22 0 Q 4 8, -12 10 Z"
                      fill="#38bdf8"
                    />
                    <circle cx="14" cy="0" r="3" fill="#fef08a" />
                  </g>
                ))}
              </g>
            ) : activeSeason === "summer" ? (
              /* SUMMER: Glowing Comet & Paper Star Glider */
              <g>
                <path d="M -80 0 L 20 -8 L 20 8 Z" fill="url(#flightTrailGrad)" opacity="0.75" />
                <circle cx="24" cy="0" r="8" fill="#22d3ee" />
                <circle cx="24" cy="0" r="16" fill="rgba(34, 211, 238, 0.3)" />
              </g>
            ) : (
              /* AUTUMN: Floating Warm Sky Lanterns (Đèn Trời Thu) */
              <g>
                {[
                  { x: 0, y: 0, s: 1 },
                  { x: 64, y: -16, s: 0.8 },
                  { x: -56, y: 12, s: 0.85 },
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

        {/* Falling Snowflakes / Sakura Petals / Fireflies / Maple Leaves */}
        <g>
          {PARTICLES.map((p) => (
            <g key={p.id} className="season-particle" transform={`translate(${p.cx}, ${p.cy})`}>
              {activeSeason === "winter" ? (
                <circle r={p.r} fill="#f8fafc" opacity="0.85" />
              ) : activeSeason === "spring" ? (
                <ellipse rx={p.r * 1.5} ry={p.r * 0.9} fill="#f9a8d4" opacity="0.85" />
              ) : activeSeason === "summer" ? (
                <circle r={p.r * 1.1} fill="#fde047" opacity="0.9" />
              ) : (
                <polygon points={`0,-${p.r * 1.8} ${p.r * 1.5},0 0,${p.r * 1.8} -${p.r * 1.5},0`} fill="#fb923c" opacity="0.88" />
              )}
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}
