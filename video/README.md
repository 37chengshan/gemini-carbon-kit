# `gemini-carbon-kit` Screen-Recording Style Remotion Demo & Cover Suite (v3)

Screen Studio / Arc / Linear-inspired **simulated macOS desktop screen-recording** launch video and 3-ratio cover suite for **`gemini-carbon-kit`**:

1. **`GeminiCarbonLandscape`** (`1920×1080`, `16:9`, 45s @ 30fps) — Full simulated macOS Sequoia light desktop with smooth critically-damped camera zoom/pan, vector cursor movement, and concentric click ripples.
2. **`GeminiCarbonVertical`** (`1080×1920`, `9:16`, 45s @ 30fps) — Dedicated cropped-focus portrait camera track following active window regions across the same live macOS desktop stage (never a shrunk full desktop with empty top/bottom bars).
3. **Three Desktop-Capture Launch Covers (`<Still>`)**:
   - `Cover16x9` (`1920×1080` — Bilibili / YouTube / X)
   - `Cover9x16` (`1080×1920` — Douyin / Reels / Shorts)
   - `Cover3x4` (`1080×1440` — Xiaohongshu / Douyin 3:4 Feed)

## Screen-Recording Storyboard (`45s` Continuous Desktop Flow)

- **`00:00 – 00:07` · `gemtask` CLI Dispatch**: Camera zooms into macOS Terminal as `gemtask start --folder ~/code/payment-api --prompt-file specs/fix-42.md --id fix-42` types out and prints the JSON dispatch receipt (`folder_pick: "kept"`, `0 popups`).
- **`00:07 – 00:14.5` · Gemini Desktop App Running**: Camera pans to the Gemini App window (`Task Mode · Carbon · payment-api`), where `fix-42` appears in the sidebar (`2/4` slots active) and executes offline native file & `pytest` tools.
- **`00:14.5 – 00:22` · Live `.gemini-tasks/status.json` Mutation**: Finder/Editor window reveals `fix-42.status.json` updating `step` milestones in real time before writing `fix-42.md` (`STATUS: DONE`) and flipping `"state": "done"`.
- **`00:22 – 00:28.5` · `gemwatch` Scrolling Logs**: Terminal switches to the `gemwatch` 3-second polling tab; logs scroll smoothly until `notified fix-42 done` fires the webhook (`200 OK`, secret URL redacted).
- **`00:28.5 – 00:34.5` · Orca Webhook Wakeup**: Top-right macOS frosted notification slides in and Orca runs the post-sandbox pipeline (`git push`, `gh pr create #128`, `gemtask ack fix-42`).
- **`00:34.5 – 00:41` · GitHub `PR #128` Opened & Green**: Browser opens `37chengshan/payment-api/pull/128` as CI checks flip to green (`14/14 passed`), then pulls back to the full desktop overview.
- **`00:41 – 00:45` · Minimal Outro**: Soft frosted veil with `gemini-carbon-kit` + `github.com/37chengshan/gemini-carbon-kit`.

## Windows Render Commands (PowerShell / CMD)

```powershell
cd video
npm install

# 1. Typecheck (verify zero TypeScript errors)
npm run typecheck

# 2. Render 16:9 MP4, 9:16 MP4, and all 3 PNG covers into ..\out\
npm run render:all
```
