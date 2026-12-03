# `gemini-carbon-kit` Remotion Video & Cover Suite

This directory contains the Remotion (React + TypeScript) project for rendering:
1. **`GeminiCarbonLandscape`** (`1920x1080`, `16:9`, 48s @ 30fps) — Full landscape concept + end-to-end demo video for **Bilibili / YouTube / X**.
2. **`GeminiCarbonVertical`** (`1080x1920`, `9:16`, 48s @ 30fps) — Native mobile-first vertical layout for **Douyin / Shorts / Xiaohongshu**, with subtitles placed above bottom platform UI overlays.
3. **Three Aspect-Ratio Launch Covers (`<Still>`)**:
   - `Cover16x9` (`1920x1080` — Bilibili / YouTube / X Article)
   - `Cover9x16` (`1080x1920` — Douyin / Reels / Shorts)
   - `Cover3x4` (`1080x1440` — Xiaohongshu / Douyin 3:4 Feed Cover)

All compositions include synchronized bilingual subtitles (`zh` + `en`) and **zero voiceover/audio dependencies**—and require zero external web fonts or network requests at render time.

## Timeline Structure (48 Seconds / 1440 Frames @ 30 fps)

- **`00:00 – 00:16` (`frames 0–479`) — Act I: Concept & Architecture**
  - Animated topology linking **Gemini Desktop App (Carbon Task Mode)** with **01 Task State Machine (`gemtask` + `gemwatch`)**, **02 Google Drive Sync (`gemdrive`)**, and **03 Windows Local MCP (`gemini-local-mcp`)**.
- **`00:16 – 00:24` (`frames 480–719`) — Act II, Step 1: Zero-Popup Dispatch**
  - `gemtask start` attaches the connected repository, checks Carbon Task Mode, and injects the `.status.json` + `.md` contract footer.
- **`00:24 – 00:32` (`frames 720–959`) — Act II, Step 2: Live `status.json` Transitions**
  - Live transition of `.gemini-tasks/fix-42.status.json` (`running` steps → `done`) alongside `fix-42.md` ending in `STATUS: DONE`.
- **`00:32 – 00:40` (`frames 960–1199`) — Act II, Step 3: 3-Second Watcher Wakeup**
  - `gemwatch` 3.0s polling radar detects completion and POSTs `{"id":"fix-42","state":"done"}` to wake the external orchestrator.
- **`00:40 – 00:48` (`frames 1200–1439`) — Act II, Step 4: Automated Verification & PR**
  - Orchestrator acknowledges `fix-42`, pushes the branch, and opens Pull Request `#128`.

## Prerequisites (Windows / macOS / Linux)

- **Node.js 18+** and **npm 9+** (Remotion v4 automatically bundles headless Chromium and FFmpeg on first render).

## Install & Render Commands

Run from `video/` (works identically in Windows PowerShell, Command Prompt, or macOS/Linux bash):

```bash
cd video
npm install

# Optional: Verify TypeScript types
npx tsc --noEmit

# Optional: Interactive preview in Remotion Studio
npx remotion studio src/index.ts
```

### Render Both Videos (16:9 Bilibili + 9:16 Douyin)

```bash
# 16:9 Landscape MP4 (1920x1080, H.264)
npx remotion render src/index.ts GeminiCarbonLandscape out/gemini-carbon-kit-16x9.mp4 --codec=h264

# 9:16 Vertical MP4 (1080x1920, H.264)
npx remotion render src/index.ts GeminiCarbonVertical out/gemini-carbon-kit-9x16.mp4 --codec=h264
```

### Render All Three Cover Ratios (16:9, 9:16, 3:4)

```bash
npx remotion still src/index.ts Cover16x9 out/cover-16x9.png
npx remotion still src/index.ts Cover9x16 out/cover-9x16.png
npx remotion still src/index.ts Cover3x4 out/cover-3x4.png
```

*(Standalone zero-dependency SVG/HTML cover sources are also available in [`../launch/covers/`](../launch/covers/).)*
