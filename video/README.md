# `gemini-carbon-kit` Light-Mode Remotion Video & Cover Suite

Apple / Linear / Vercel-inspired light-theme product launch video and multi-ratio cover suite for **`gemini-carbon-kit`**:

1. **`GeminiCarbonLandscape`** (`1920×1080`, `16:9`, 48s @ 30fps) — Landscape launch video for **Bilibili / YouTube / X** (`title ≥ 88px`, `body ≥ 40px`).
2. **`GeminiCarbonVertical`** (`1080×1920`, `9:16`, 48s @ 30fps) — Dedicated mobile-native vertical layout (never scaled-down landscape!) for **Douyin / Shorts / Xiaohongshu** (`title ≥ 88px`, `body ≥ 48px`, bottom safe zone reserved above platform overlays).
3. **Three Dedicated Light-Mode Launch Covers (`<Still>`)**:
   - `Cover16x9` (`1920×1080` — Bilibili / YouTube / X)
   - `Cover9x16` (`1080×1920` — Douyin / Reels / Shorts, safe within `y: 240–1580`)
   - `Cover3x4` (`1080×1440` — Xiaohongshu / Douyin 3:4 Dual-Column Feed)

## Visual & Motion Highlights

- **Light-Mode Optical System**: Warm ivory & cool alabaster canvases (`#FAF9F6` / `#F7F8FB`), pure white elevated porcelain cards (`#FFFFFF`) with 4-layer Shadow-as-Border depth, and soft Google Blue (`#4285F4`), Green (`#34A853`), and Purple (`#8B5CF6`) accents.
- **13 Tight Visual Beats (Every 3–4 Seconds)**:
  - `00:00 – 00:04`: 3D perspective card flip (`Before: Manual GUI` → `After: Zero-Popup Local Agent`) with specular sheen sweep.
  - `00:04 – 00:16`: Progressive 3-pillar light Bento (`gemtask + gemwatch`, `gemdrive`, `gemini-local-mcp`) with animated light-beam bus and optical zoom-through transition.
  - `00:16 – 00:24`: Light terminal `gemtask start` typewriter → 4-slot Carbon concurrency pool activation.
  - `00:24 – 00:32`: Pre-tokenized `status.json` syntax-highlighted typewriter (`running` → `done` row pulse) + `.md` `STATUS: DONE` stamp.
  - `00:32 – 00:40`: SVG `3.0s` countdown ring (`tabular-nums` elastic ticks + dual zero-crossing ripples) + high-speed Webhook light-beam waking Orca.
  - `00:40 – 00:48`: GitHub `PR #128` morphing from spinning checks to emerald green checkmark with celebratory particle burst → clean Apple-style brand lockup.

## Windows Render Commands (PowerShell / CMD)

Run inside `video\` on Windows (Node.js 18+ required; Remotion v4 automatically manages headless Chromium & FFmpeg):

```powershell
cd video
npm install

# 1. Typecheck (verify zero TypeScript errors)
npm run typecheck

# 2. One-command render (outputs MP4s + PNG covers directly into ..\out\)
npm run render:all
```

### Individual Render Commands (PowerShell / CMD)

```powershell
# 16:9 Landscape Video (1920x1080 MP4)
npx remotion render src/index.ts GeminiCarbonLandscape ../out/gemini-carbon-kit-16x9.mp4 --codec=h264 --crf=18

# 9:16 Vertical Video (1080x1920 MP4)
npx remotion render src/index.ts GeminiCarbonVertical ../out/gemini-carbon-kit-9x16.mp4 --codec=h264 --crf=18

# 3 Light-Mode Covers (PNG) to ..\out\ and ..\launch\covers\
npx remotion still src/index.ts Cover16x9 ../out/cover-16x9.png
npx remotion still src/index.ts Cover9x16 ../out/cover-9x16.png
npx remotion still src/index.ts Cover3x4  ../out/cover-3x4.png

npx remotion still src/index.ts Cover16x9 ../launch/covers/cover-16x9.png
npx remotion still src/index.ts Cover9x16 ../launch/covers/cover-9x16.png
npx remotion still src/index.ts Cover3x4  ../launch/covers/cover-3x4.png
```

### Generate Contact Sheet (`sheet-16x9.jpg`) via FFmpeg on Windows

```powershell
ffmpeg -y -i ../out/gemini-carbon-kit-16x9.mp4 -vf "fps=1/4,scale=480:-1,tile=4x3" -q:v 2 ../out/sheet-16x9.jpg
```
