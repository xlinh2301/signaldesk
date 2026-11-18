# SignalDesk (`vercel-light`)

Multi-platform social media engagement & metrics crawler workbench (**TikTok**, **Facebook**, **Instagram**, **Threads**) built with **Next.js 16 (App Router)** and **FastAPI** on Vercel Serverless Functions.

Supports single-link and batch URL crawling, automatic `.xlsx` spreadsheet URL extraction, engagement rate (`ER%`) calculation, optional proxy/API fallback configuration, and `.xlsx` report export.

---

## 🌐 Live Vercel Deployments by Version

| Version | Status | Production Alias | Immutable Deployment URL | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **`v0.5.0`** *(Latest)* | 🟢 Production | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-dlp4q0fri-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-dlp4q0fri-nickclonemail1-2924s-projects.vercel.app) | Full-viewport auto-switching 4-seasons background, compact intro & QR bar, larger crawl workspace, and responsive tablet/mobile card-table layout |
| **`v0.4.0`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-l8mqujxle-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-l8mqujxle-nickclonemail1-2924s-projects.vercel.app) | Add 4-Seasons (`Xuân`, `Hạ`, `Thu`, `Đông`) auto-switching SVG + GSAP `MotionPathPlugin` banner with interactive Santa & Reindeer sleigh |
| **`v0.3.0`** | 🟢 Production | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-6vyi84cff-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-6vyi84cff-nickclonemail1-2924s-projects.vercel.app) | Dark-mode SVGator-inspired UI redesign with `Be Vietnam Pro`, `Plus Jakarta Sans` & `JetBrains Mono` typography |
| **`v0.2.3`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-botu0p22z-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-botu0p22z-nickclonemail1-2924s-projects.vercel.app) | Add interactive `BoopFace` animated robot avatar during active crawl sessions |
| **`v0.2.2`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-9284rrref-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-9284rrref-nickclonemail1-2924s-projects.vercel.app) | Embed static MoMo/VietQR image (`/qr-coffee.jpg`) & add full `VI` / `EN` bilingual language switcher |
| **`v0.2.1`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-putnyull4-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-putnyull4-nickclonemail1-2924s-projects.vercel.app) | Add Buy Me a Coffee QR support card & custom feature contact (`nxlinh2301@gmail.com`) |
| **`v0.2.0`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-reufxcn7b-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-reufxcn7b-nickclonemail1-2924s-projects.vercel.app) | Fix TikTok SSR rehydration (`__UNIVERSAL_DATA_FOR_REHYDRATION__`), `/photo/` URL normalization, and engine fallback validation |
| **`v0.1.0`** | 📦 Archived | [https://vercel-light-ashy.vercel.app](https://vercel-light-ashy.vercel.app) | [https://vercel-light-lu8zxzqnp-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-lu8zxzqnp-nickclonemail1-2924s-projects.vercel.app) | Public crawler workbench redesign (`dpl_CjkgmbCZvCnL95EMreHbQhTjPFhz`) |
| **`v0.0.2`** | 📦 Archived | — | [https://vercel-light-djg0tr6u9-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-djg0tr6u9-nickclonemail1-2924s-projects.vercel.app) | Pre-workbench production build |
| **`v0.0.1`** | 📦 Archived | — | [https://vercel-light-nwq8aoq3q-nickclonemail1-2924s-projects.vercel.app](https://vercel-light-nwq8aoq3q-nickclonemail1-2924s-projects.vercel.app) | Initial foundation deployment (`dpl_ByNt2X21Rmog1n4dNivy6TKsGpZw`) |

- **Vercel Project Dashboard**: [https://vercel.com/nickclonemail1-2924s-projects/vercel-light/deployments](https://vercel.com/nickclonemail1-2924s-projects/vercel-light/deployments)

---

## ✨ Key Features

- **4-Platform Native Extraction**:
  - **TikTok**: SSR `__UNIVERSAL_DATA_FOR_REHYDRATION__` (`statsV2`) + `/embed/v2` + `yt-dlp` + `oEmbed` fallback chain.
  - **Facebook**: Public post/reel/watch metric extraction with `permalink.php` canonical rewriting.
  - **Instagram**: Post & Reel engagement metric extraction.
  - **Threads**: Post metrics with quote & repost aggregation.
- **Spreadsheet Batch Workflow**:
  - Auto-detects URL columns from uploaded `.xlsx` files (up to 4MB, deduplicated, capped at 20 URLs per batch).
  - Exports normalized metrics (`View`, `Like`, `Comment`, `Share`, `ER%`, `Author`, `Caption`, `Status`) to `.xlsx`.

---

## 🛠️ Local Development

### 1. Python Backend & Tests
```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt pytest
.venv/bin/pytest api/tests/test_public_access.py -v
```

### 2. Next.js Frontend
```bash
npm install
npm run dev
```
