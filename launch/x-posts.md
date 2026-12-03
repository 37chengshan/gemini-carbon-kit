# X (Twitter) 发布文案：短版推文 + 实战型长文

> **方法论参考（调研自 GitHub 开源指南与本地写作风格库）**：
> - [`kenashe/x-article-toolkit`](https://github.com/kenashe/x-article-toolkit)（基于 40,478 篇 X Articles 实证统计）：标题带明确工具名＋完整度标签＋具象数字；X Article 卡片前两行（约 130 字符）用短促陈述句开局、首句不用问号；架构图封面显著优于泛化 AI 插画。
> - [`sergebulaev/x-skills`](https://github.com/sergebulaev/x-skills) 与 [`codejunkie99/x-article-skills`](https://github.com/codejunkie99/x-article-skills)：首屏直接抛真实痛点与数字（如 `3 秒`、`4 路并发`），主推文不放外链（防降权，GitHub 仓库链接放一楼自评），清理空洞公关词。
> - 本地实战长文风格对齐：`先说痛点 → 架构总览（带拓扑与一条铁律）→ 三块拆解（真实踩坑与取舍）→ 经验与坑`，全角中文标点，禁用“赋能、抓手、闭环、底层逻辑、不是……而是……”等套话。

---

## 一、中文短版推文（Standard Post · 建议配 `cover-16x9.png` 或 48s 视频）

### 主推文（不带外链，保推荐流权重）

每次拿桌面版 Gemini App 干活，最烦的都是手动切窗口：开新会话、选文件夹、贴需求，跑完还得盯着看它什么时候停。算力明明够用，却没法像后台 worker 一样排进流水线。

这周把自用的 `gemini-carbon-kit` 整理开源了：macOS 端最多 4 路并发零弹窗派活，Gemini 自己维护 `status.json`，外部 3 秒监听唤醒编排器；顺手把云端子代理的 Google Drive 同步协议，还有 Windows 版的根目录沙盒 MCP 全补齐了。

你们现在多 Agent 跑重活时，怎么接桌面端客户端的？

### 一楼自评（放仓库链接）

开源仓库（MIT，纯 Python 标准库零依赖 + Remotion 演示工程）：
`https://github.com/<your-handle>/gemini-carbon-kit`

里面包含三块现成能跑的代码：
1. `gemtask` + `gemwatch`：macOS 任务状态机与 3 秒 Webhook 唤醒
2. `gemdrive`：本地目录 ↔ `Drive/gemini-dev/<项目>/` 云端子代理打包与 SHA-256 校验回写
3. `gemini-local-mcp`：给 Windows 版 Gemini 补齐本地目录读写与白名单命令

---

## 二、中文实战型长文（X Article · 建议配 `cover-16x9.png` 架构封面）

### 标题备选（3 选 1，推荐第 1 条）

1. **把桌面版 Gemini App 改造成可编排的本地 Agent：4 路并发、3 秒唤醒与跨端协同（完整开源方案）** *(推荐)*
2. **零弹窗跑通 Gemini App 自动化：从状态机、Google Drive 子代理接力到 Windows 本地 MCP**
3. **不靠手动切窗口：我们怎么把 Gemini 桌面端接进多 Agent 编排流水线（附 MIT 源码）**

### 卡片前两行导语（约 95 字，适配 X Article 折叠前预览区）

桌面版 Gemini App 里的 Carbon 任务模式算力很猛，但它默认只是个孤立的聊天窗口。这周我把跑顺的一套本地编排方案拆出来开源成 `gemini-carbon-kit`，一次解决派活、零弹窗、云端子代理同步和 Windows 缺本地目录这四件事。

---

### 正文

#### 先说痛点

用桌面版 Gemini App 审代码、写单测、改模块，迟早会撞上同一堵墙：它太像一个必须人手伺候的图形软件了。

你得手动点“发起新对话”，切到任务模式，确认模型在 Carbon，选好关联文件夹，把写好的规格书贴进去。等它跑上十分钟，你还得时不时切过去看一眼侧边栏变没变成“准备就绪”。有时候它在对话框里洋洋洒洒答完了，文件却没落盘；有时候终端命令一碰网络，弹出一张权限确认卡，整个后台流水线当场卡死。

更别提跨端协同里的两个断层：第一，本地会话派出去的云端子代理（Subagent）只能调 `drive:*` 工具，根本读不到本地代码库；第二，切到 Windows 机器上，桌面版连“选择本地文件夹”的入口都没有。

我想让桌面版 Gemini 像一个守规矩的后台 worker：能排队派活、能自己报进度、跑完 3 秒内叫醒主编排器验收，而且全程零弹窗。下面这套就是现在稳定跑着的方案，今天整理成 `gemini-carbon-kit`（MIT 协议）全部开源。

#### 架构总览

整套工具拆成三块，各司其职：

```text
┌──────────────────────┐    3s status.json    ┌─────────────────────────┐
│ 外部编排器 (Orca 等)  │ ◄── Webhook 唤醒 ─── │  gemtask + gemwatch     │
└──────────┬───────────┘                      │  (队列 / 锁 / 状态判定)  │
           │ 派发任务规格                      └────────────┬────────────┘
           ▼                                               │ macOS AX / 本地契约
┌──────────────────────────────────────────────────────────▼────────────┐
│                  Gemini Desktop App (Carbon 任务模式)                  │
│          只用内置离线工具 · 维护 <id>.status.json + <id>.md           │
└──────────┬───────────────────────────────────────────────┬────────────┘
           │ gemdrive 打包/校验                            │ stdio JSON-RPC
           ▼                                               ▼
┌──────────────────────────────┐             ┌──────────────────────────┐
│ Drive/gemini-dev/<项目>/      │             │ gemini-local-mcp         │
│ 云端子代理并行读写 + SHA-256  │             │ Windows 根目录沙盒与白名单│
└──────────────────────────────┘             └──────────────────────────┘
```

- **任务状态机（`gemtask` + `gemwatch`）**：负责排队控制并发（默认最多 4 路）、驱动 macOS 无障碍接口发任务、核对侧边栏与本地状态文件，并在完成瞬间调 Webhook 通知编排器。
- **云盘同步层（`gemdrive`）**：定义本地目录与 `Drive/gemini-dev/<项目>/` 的快照与回写契约，让只能用 Google Drive 的云端子代理也能参与改代码。
- **Windows 本地 MCP（`gemini-local-mcp`）**：纯 Python 标准库实现的最小 MCP 服务端，把文件读写、搜索、白名单命令和 `status.json` 维护全部锁死在单个工作根目录内。

一条铁律：**沙盒内只干纯本地的读写和离线单测，任何联网动作（推分支、装新包、调外部接口）一律留给沙盒外的编排器。** 权限边界划死，弹窗才会彻底消失。

#### 第一块：任务状态机，双重判定与 3 秒唤醒

在 macOS 上，`gemtask start` 拿到目录和任务规格后，先抢一把 `fcntl` 文件锁，保证同一时刻只有一套 UI 动作在跑。接着通过无障碍树做四件事：新建会话、切到任务模式、校验当前模型前缀是不是 `Carbon`、挂载工作目录，最后在提示词末尾自动拼上一段自动化契约，点发送，再切回空白新对话让侧边栏露出状态后缀。

这个设计源于两个真实的坑：

第一个坑是“光说不练”。模型偶尔会在聊天窗口里把方案讲得头头是道，却忘了把结果写成文件。只看 UI 侧边栏变成“准备就绪”，拿不到可机读的产物；反过来只看文件，万一任务卡在某张确认卡上，外面的脚本又会一直傻等。

所以 `evaluate_task()` 做了双重判定：
1. 任务一开工，Gemini 必须先建 `.gemini-tasks/<id>.status.json`，写明 `state="running"` 和当前 `step`；每过一个里程碑覆盖一次 `step`。
2. 全部干完后，先把结论、改动清单、验证方式和遗留项写进 `.gemini-tasks/<id>.md`，最后一行单独写 `STATUS: DONE` 或 `STATUS: FAILED`，再把 `status.json` 改成 `done` 或 `failed`。
3. 如果侧边栏已经变成“准备就绪”超过两分钟，磁盘上还没有报告文件，状态机就会标成 `ready-no-file`，直接用 `gemtask nudge <id>` 点进原会话催它补写报告。

第二个坑是回报链路。Gemini 自己的命令沙盒挡掉了本机回环网络和主目录敏感配置，它没法在沙盒里直接调编排器的 CLI。所以我们把汇报拆到沙盒外：`gemwatch` 每 3 秒扫一遍未确认（un-acked）任务的 `status.json`，一旦看到 `done` 或 `failed`，立刻向配置文件里的 Webhook 发一次 JSON 通知，并把任务 ID 记入已发送集合防重。编排器平时完全休眠，任务跑完 3 秒内就能接手验收。

#### 第二块：Google Drive 同步，让云端子代理也能改代码

用过 Gemini 内置子代理（`invoke_subagent`）的人都知道，子代理并发能力很好，适合同时撒出去查资料、审不同模块，但它跑在云端容器里，摸不到你电脑上的代码目录，手里只有一套 `drive:*` 工具。

为了让云端子代理也能直接参与本地项目开发，`gemdrive` 定了一套很轻的目录约定：`Drive/gemini-dev/<项目>/`，底下分 `snapshots/` 和 `outbox/` 两个子目录。

1. **打包上云（`gemdrive pack`）**：按 `.gitignore` 和默认敏感规则过滤掉 `.git`、`node_modules`、`.env*`、私钥文件，一次生成三份文件：`manifest.json`（记录每个文件的 `sha256`）、`context.md`（拼好的纯文本代码索引包，子代理直接调一次 `drive:read_file_content` 就能读完全仓）以及 `bundle.tar.gz`（供需要进云端沙盒解压跑脚本的场景下载）。
2. **隔离回写**：多个子代理同时读同一个只读的 `<snapshot_id>`，各自把修改结果写进 `outbox/<subtask_id>.result.json` 和 `.report.md`。互不抢锁，也不会互相覆盖。
3. **哈希门禁拉回（`gemdrive apply`）**：本地主代理把 `result.json` 拉回来后，`gemdrive apply` 先做一轮原子预检：拦截任何带 `..` 或软链逃逸的路径，再拿每个待改文件的 `base_sha256` 跟本地当前文件的哈希比对。只要本地文件在快照之后被人动过，整批回写直接中止并报冲突（支持 `--dry-run` 预览），绝不静默覆盖本地改动。

#### 第三块：Windows 本地 MCP，零依赖锁死单目录

到了 Windows 平台，桌面版 Gemini 没有关联本地文件夹的按钮。与其装一堆重型依赖，我们直接用 Python 3.10+ 标准库写了一个单文件能跑的 stdio MCP 服务端 `mcp/gemini_local_mcp.py`。

它只提供最刚需的 8 个工具：`read_file`、`write_file`、`replace_in_file`、`list_directory`、`search_files`、`run_command`，外加专门对接状态机的 `read_status` 和 `write_status`。Windows 端配好之后，外面的 `gemwatch` 照样能用同一套 3 秒轮询逻辑盯进度。

安全上卡死三条边界：
- **根目录牢笼（`--root`）**：所有传入路径先 `Path.resolve()`，再用 `is_relative_to(root)` 校验。不管是 `../` 相对跳转、跨盘符访问，还是目录软链逃逸，一律直接拒绝；`.env*`、`*.pem`、`*.key` 默认拉黑不可读写。
- **无 Shell 命令白名单**：`run_command` 强制 `shell=False`，不经过 `cmd.exe` 或 PowerShell 解析，从根上掐断 `&`、`|`、`;` 注入；只放行 `--allow-cmds` 里的开发命令（如 `python`、`pytest`、`node`、`git`），而且默认拦住 `git push`、`git reset` 等写远端或破坏性子命令。
- **零外部包**：拷下仓库，PowerShell 里一行 `python C:\tools\gemini-carbon-kit\mcp\gemini_local_mcp.py --root D:\work\app` 就能握手启动，连虚拟环境都不用折腾。

#### 经验与坑

**1. 零弹窗靠的是提前分权，不是事后点允许。**
macOS 上提前把常用的工作父目录关联好，后续派活直接复用已授权标签（`kept` / `recent`）；沙盒内命令一律保持 `RequiresNetworkAccess=false`，配合 `dev_env_prefix` 修好离线 `PATH`。只要不越界、不联网，整晚连跑十几个任务也不会跳出一次系统弹窗。仓库里虽然保留了带路径和命令黑名单的 `approval_ok()` 自动审批逻辑，但那只是兜底，不弹窗才是常态。

**2. Webhook 地址和私人路径绝不进代码、绝不进日志。**
原型期最容易顺手写死本机用户名或路径。整理开源版时，所有路径、并发数、轮询间隔全部抽进了 `config.json` 和 `GEMTASK_*` 环境变量；Webhook 地址单独放在权限受限的外部文件里，`gemwatch` 发送失败时只打异常类名（如 `URLError`），不打印任何 URL 字符，避免日志泄密。

**3. 诚实面对桌面自动化的物理限制。**
这套方案不是万能银弹：macOS 上第一次添加从未见过的全新目录时，`NSOpenPanel` 仍需短暂切前台 1 秒发快捷键；单机并发受客户端限制默认封顶 4 个；特大仓库关联目录会有客户端自带的快照开销。把边界在 README 里写清楚，比吹嘘“全自动无感”有用得多。

---

这套小工具搭完之后，最直观的变化是：桌面版 Gemini 从一个“需要人盯着聊天的窗口”，变成了编排器手里随时能派活、3 秒内能收工汇报的可靠苦力。代码、协议模板、离线单测和横竖屏演示工程都在仓库里了，欢迎自取改造。

---

## 三、English X Launch Copy (Short Post + Long-Form X Article)

### Short Post (Main Tweet — No Link in Body)

The Gemini desktop app gives you generous Carbon Task Mode capacity, yet behaves like a manual GUI chat app—new chat, pick folder, paste spec, babysit the sidebar.

I just open-sourced `gemini-carbon-kit` (MIT) to turn it into an orchestratable, zero-popup local coding worker:
- 4-slot macOS task state machine + 3s `status.json` webhook wakeup
- `Drive/gemini-dev/<project>/` snapshot & SHA-256 patch relay for cloud subagents
- Zero-dependency root-jailed Local MCP server for Windows

How are you wiring desktop AI apps into your multi-agent pipelines right now?

### Self-Reply (Link Tweet)

Repo + docs + offline test suite + Remotion source (MIT):
`https://github.com/<your-handle>/gemini-carbon-kit`

### English X Article Headline & Hook

- **Headline**: **Turning the Gemini Desktop App Into an Orchestratable Local Agent: 4-Slot State Machine, Drive Relay & Windows MCP (Full Setup)**
- **Card Hook (~125 chars)**: Desktop AI apps have serious compute, yet trap you in manual UI clicks. We built a 3-part open-source kit to automate them end to end.
