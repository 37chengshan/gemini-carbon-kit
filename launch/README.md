# `gemini-carbon-kit` Launch Assets (`launch/`)

This folder packages ready-to-publish release copy and three aspect-ratio cover graphics for launching **`gemini-carbon-kit`**.

## Contents

- [`x-posts.md`](./x-posts.md) — **X (Twitter) Short Post + Practical Long-Form Article (`实战型长文`)** (Chinese + English editions, grounded in empirical X Article structure & de-AI-slop rules, plus first-reply link block so main-post reach is not throttled).
- [`bilibili-douyin.md`](./bilibili-douyin.md) — **Bilibili (16:9) & Douyin / Xiaohongshu (9:16 & 3:4)** titles, descriptions, chapter timestamps matching the 48s video, and topic tags.
- [`covers/`](./covers/) — **Three Aspect-Ratio Covers (`16:9`, `9:16`, `3:4`)**:
  - `cover-16x9.svg` (`1920×1080` — Bilibili / YouTube / X)
  - `cover-9x16.svg` (`1080×1920` — Douyin / Shorts Fullscreen)
  - `cover-3x4.svg` (`1080×1440` — Douyin / Xiaohongshu 3:4 Feed Cover)
  - `preview.html` — Local browser gallery showing all three covers side by side.

## Rendering Cover PNGs & Videos

### Option A: Render High-DPI PNG Covers & Dual-Ratio MP4s via Remotion (Recommended on Windows / macOS)

From [`../video/`](../video/):

```bash
cd video
npm install

# Render 3 cover PNGs directly into ../launch/covers/
npx remotion still src/index.ts Cover16x9 ../launch/covers/cover-16x9.png
npx remotion still src/index.ts Cover9x16 ../launch/covers/cover-9x16.png
npx remotion still src/index.ts Cover3x4  ../launch/covers/cover-3x4.png

# Render 16:9 Bilibili Landscape MP4 (1920x1080)
npx remotion render src/index.ts GeminiCarbonLandscape out/gemini-carbon-kit-16x9.mp4 --codec=h264

# Render 9:16 Douyin Vertical MP4 (1080x1920)
npx remotion render src/index.ts GeminiCarbonVertical out/gemini-carbon-kit-9x16.mp4 --codec=h264
```

### Option B: Rasterize Standalone SVGs Without Node/Remotion

If `resvg` or `rsvg-convert` is installed:

```bash
resvg launch/covers/cover-16x9.svg launch/covers/cover-16x9.png
resvg launch/covers/cover-9x16.svg launch/covers/cover-9x16.png
resvg launch/covers/cover-3x4.svg  launch/covers/cover-3x4.png
```
