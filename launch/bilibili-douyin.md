# B 站（16:9 横屏）与抖音 / 小红书（9:16 竖屏 & 3:4 封面）发布文案

配套视频与封面文件：
- **B 站视频**：`video/out/gemini-carbon-kit-16x9.mp4`（1920×1080，48 秒，中英双语字幕，无配音）
- **B 站封面**：`launch/covers/cover-16x9.png`（由 `Cover16x9` 或 `cover-16x9.svg` 渲染）
- **抖音视频**：`video/out/gemini-carbon-kit-9x16.mp4`（1080×1920，48 秒，底部预留抖音信息流安全区）
- **抖音 / 小红书封面**：全屏流用 `launch/covers/cover-9x16.png`，双列信息流用 `launch/covers/cover-3x4.png`

---

## 一、B 站（Bilibili · 科技区 / 计算机技术 / 开源项目）

### 标题备选（≤ 40 字，推荐第 1 条）

1. **【开源】把桌面版 Gemini App 改造成可编排的本地 Agent：零弹窗 4 路并发 + 3 秒唤醒 + Win 本地 MCP** *(推荐)*
2. **拒绝手动切窗口！我写了一套状态机 + 云盘接力 + 本地 MCP，把 Gemini 桌面端接进自动化流水线**
3. **纯 Python 标准库零依赖！开源 gemini-carbon-kit：让 Gemini App 像后台 Worker 一样排队写代码**

### 视频简介（可直接粘贴）

桌面版 Gemini App（Carbon 任务模式）算力充沛，但默认只能手动点窗口、贴需求、盯进度；云端子代理读不到本地代码，Windows 版还缺本地文件夹入口。

这期把我们实战打磨的编排套件 `gemini-carbon-kit`（MIT 协议）整理开源了，一共三块：
1. 任务状态机（`gemtask` + `gemwatch`）：macOS 无障碍派活、最多 4 路并发、`<id>.status.json` + `.md` 双重完成判定，3 秒文件监听触发 Webhook 唤醒外部编排器，全程零权限弹窗。
2. 云盘协同协议（`gemdrive`）：本地仓库一键打包到 `Drive/gemini-dev/<项目>/`，让只能用 `drive:*` 的云端子代理并行参与开发，拉回时自动做 SHA-256 基线防冲突校验。
3. Windows 本地 MCP（`gemini-local-mcp`）：纯 Python 标准库零外部依赖，严格限定在 `--root` 工作根目录内，带可执行程序白名单与状态文件读写工具。

⏱️ 空降时间轴：
00:00 痛点与三合一整体架构（状态机 + 云盘同步 + Win MCP）
00:16 第一步：gemtask 自动派活、复用目录与注入零弹窗契约
00:24 第二步：沙盒内改代码跑离线单测，实时维护 status.json
00:32 第三步：gemwatch 3 秒轮询捕获完成态，秒级唤醒编排器
00:40 第四步：编排器自动验收报告、提交分支并拉起 PR

开源地址见置顶评论！觉得有用欢迎一键三连支持～

### B 站标签（Tags · 最多 10 个）

`AI Agent` `开源项目` `Gemini` `MCP` `自动化编程` `Python` `开发者工具` `多智能体` `独立开发` `软件工程`

### B 站置顶评论模板

仓库已开源（MIT License）：`https://github.com/<your-handle>/gemini-carbon-kit`
包含完整 Python 包（`gemtask` / `gemwatch` / `gemdrive` / `gemini-local-mcp`）、14 项离线单测、Google Drive 云端子代理提示词模板，以及本期视频同款 Remotion 横竖屏工程源码，欢迎 Star & PR！

---

## 二、抖音 / 视频号 / 小红书（竖屏短视频文案）

### 短标题（前 18 字直给反差与结果）

1. **把 Gemini 桌面端改造成零弹窗自动干活的本地 Agent** *(推荐)*
2. **4 路并发 + 3 秒唤醒：开源我的 Gemini 桌面编排套件**
3. **补齐 Windows 本地目录与云盘接力：gemini-carbon-kit 开源**

### 作品正文 / 简介（适配抖音与小红书折叠区）

很多人装了桌面版 Gemini App，还是只能手动开窗口、复制粘贴喂代码，跑完了还得切回去盯结果。

这周把自用的 `gemini-carbon-kit` 整理开源了（MIT），48 秒带你看完三块核心设计：
🔹 **任务状态机**：macOS 自动排队派活（最多 4 路并发），Gemini 自己写 `status.json` 报进度，跑完 3 秒内自动唤醒外部编排器验收开 PR，全程零系统弹窗。
🔹 **Google Drive 云盘接力**：一行命令把本地代码打包进 `Drive/gemini-dev/<项目>/`，让摸不到本地硬盘的云端子代理也能并行改代码，拉回自带 SHA-256 哈希防覆盖校验。
🔹 **Windows 本地沙盒 MCP**：纯 Python 标准库零依赖，给没法选本地文件夹的 Windows 版 Gemini 补齐读写、搜索与白名单命令工具，严格锁死在单个工作目录内。

需要源码的朋友看主页 / 评论区关键字 `gemini-carbon-kit`！

### 抖音 / 小红书话题标签

`#AIAgent` `#开源项目` `#Gemini` `#MCP协议` `#程序员` `#独立开发` `#自动化工作流` `#Python编程`
