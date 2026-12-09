# ClipForge 🔪

[English](README.md) | **中文版** | [日本語版](README.ja.md)

[![CI](https://github.com/lis022892-dot/clipforge/actions/workflows/ci.yml/badge.svg)](https://github.com/lis022892-dot/clipforge/actions/workflows/ci.yml)

**把一条长视频变成一周的短视频素材——先规划，再真正动手剪出来。**

ClipForge 会读取长视频的文字稿，对每一段内容按短视频的钩子潜力打分（硬数字、提问、对比转折、操作方法、省钱省时、情绪张力），并生成一份按分数排名、互不重叠的切片计划，每条切片都附有钩子句、标题、发布文案以及“为什么有效”的理由。配合 `render` 命令，它还能更进一步，**直接为你剪出真实的视频文件**（通过你系统中的 ffmpeg）。本地优先、零 Python 依赖、开箱即支持双语（英文 + 中文）。

> ClipForge 只处理你提供的媒体和文字稿。它不会下载、抓取或上传任何内容，也绝不会修改你的源视频。

> **Forge 系列的一员** —— 开拍之前，先用 [PromptForge AI](https://github.com/lis022892-dot/promptforge-ai) 规划分镜。

## 完整工作流

```
1. 获取文字稿            2. 规划            3. 检查 / 导出            4. 剪切            5. 发布
─────────────────────    ───────────────    ──────────────────────    ──────────────    ─────────────
YouTube Studio           clipforge plan     Markdown 计划             clipforge render  计划中的标题 +
字幕下载、               排出最佳的         JSON / CSV 供             逐条剪出          文案，
Whisper / faster-        15–60s 窗口，      电子表格使用，            clip-01.mp4 等，  话题标签
whisper JSON，或         彼此从不           合集 SRT 供               如有需要还附      一并备好
你自己的 SRT             重叠               剪辑软件使用              compilation.mp4
```

## 安装

```bash
pip install git+https://github.com/lis022892-dot/clipforge
# 可选，仅 `render` 需要：安装 ffmpeg (https://ffmpeg.org/download.html)
```

需要 Python 3.10+。无需任何第三方 Python 包。

## 第 1 步 —— 获取文字稿（任选其一）

| 来源 | ClipForge 接受的格式 |
|---|---|
| YouTube Studio → 字幕 → 下载 | `.srt` |
| WhisperX（对齐 + 说话人分离） | 其 `.json` 输出 —— **最佳输入**：词级时间、说话人和置信度可驱动按词对齐的剪切（见下文） |
| Whisper / faster-whisper / whisper.cpp | 其 `.json` 输出（有词级时间则用词级，否则用带 start/end/text 的片段） |
| 你的剪辑软件导出的字幕 | `.srt` |
| 以 `[00:12]` 或 `00:12` 开头的文本文件 | 带时间戳的文本 |
| 完全没有时间的纯脚本 | 纯文本 —— 时间根据语速估算（英文 ≈ 2.5 词/秒，中文等 CJK ≈ 4 字/秒） |

## 第 2 步 —— 规划切片

```bash
clipforge plan talk.srt                      # 排名后的 Markdown 计划
clipforge plan talk.srt --top 3              # 只保留最佳的 3 条
clipforge plan talk.srt --min 20 --max 45    # 自定义窗口长度
clipforge plan talk.srt --min-score 20       # 丢弃弱切片
clipforge plan talk.srt --format json        # md | json | csv | srt
clipforge plan talk.json --format srt --speaker-prefix   # [SPEAKER_00] 字幕条标签
```

### 带词级时间的输入（WhisperX / Whisper JSON）剪得更好

当文字稿带有词级时间时，ClipForge 会充分利用它们：

- **切点对齐词边界** —— 一条切片在其第一个词之前 0.15s 打开、在最后一个词之后 0.25s 关闭，因此任何词都不会被拦腰切断。计划中会记录每个边界由哪些词锚定。
- **说话人切换是剪切信号** —— 停顿 ≥0.3s 后出现的新说话人是最强的自然接缝，优先级高于普通停顿；同说话人不足 2s 的碎片会并入相邻片段，而由另一位说话人回答的提问会获得钩子加分。
- **尊重置信度** —— 得分 < 0.4 的词（或因 WhisperX 无法对齐而插值得到的词）绝不锚定切点；`avg_logprob < −1.0` 的片段保留位置，但分数 ×0.7 并标记为 `low_confidence`；若某片段中 >30% 的词是插值得到的，则回退到片段级时间。
- **合集 SRT 会重新分组词** —— 将词重新组合成易读的字幕条（在说话人/句子/静音处硬断行，对长度和阅读速度设软限制），而不是一个片段一条字幕。

`srt` 格式是一种*合集字幕*：把所有选中的切片首尾相接地重新计时，可直接导入 Premiere / CapCut / DaVinci，与拼接好的成片配合使用。

## 第 3 步 —— 剪出真实视频

```bash
clipforge render talk.mp4 talk.srt --top 3 --out clips/
clipforge render talk.mp4 talk.srt --top 3 --out clips/ --join
```

在 `clips/` 中生成：

- `clip-01.mp4`、`clip-02.mp4`、…… —— 每条计划中的切片对应一个文件。剪切采用两遍精确法（先粗略定位关键帧，再逐帧精确修剪），因此边界落在计划中的词边缘上，而不是最近的关键帧。一项 silencedetect 交叉检查会在计划边界落在语音内部时在 stderr 发出警告——这是文字稿时间漂移的典型征兆。
- `compilation.mp4` —— 使用 `--join` 时，所有切片按排名顺序拼接
- `clip-plan.md` —— 生成这些文件的计划（内含标题 + 文案）

## 第 4 步 —— 发布

计划中的每条切片都已附带标题和可直接粘贴的文案（带话题标签）。把第 3 步得到的文件配上计划中的文字发布即可。

## MCP 服务器（供 AI 智能体使用）

```bash
clipforge mcp    # stdio JSON-RPC
```

工具：`plan_clips`（文字稿文本 → 以 JSON 形式输出的排名切片计划）和 `clips_compilation_srt`（→ 合集字幕，可选 `speaker_prefix`）。两者都接受 WhisperX JSON 文本，并应用相同的按词对齐剪切。可与 Claude Code、Cursor 及其他 MCP 客户端配合使用。

## 坦诚的局限

- 钩子打分是透明的启发式规则，不是神经网络模型——它快速、离线、可解释，但有时会把一条只是不错的句子排在一条精彩句子之上。理由列会告诉你每条切片*为什么*得这个分，所以你可以在几秒钟内推翻它的判断。
- 纯文本的时间是根据平均语速估算的。
- `render` 需要系统中的 ffmpeg；规划和 MCP 功能无需它即可工作。

## 开发

```bash
pip install -e . pytest
python -m pytest tests/ -q
```

采用 MIT 许可。完整的运营指南见 [docs/USAGE.md](docs/USAGE.md)，发布说明见 [CHANGELOG.md](CHANGELOG.md)。
