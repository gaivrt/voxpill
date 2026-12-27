---
title: 伪流式语音输入运行链路
type: workflow
updated: 2026-12-27 17:19
---

# 伪流式语音输入运行链路

## 用户交互语义

VoxPill 默认把右 Ctrl 作为 push-to-talk 热键。按键稳定 60 ms 后，应用保存 foreground HWND、创建 session、采集 16 kHz mono PCM，并显示不抢焦点的自动明暗 pill。按住期间，唯一的 static X-ASR transducer 从 1.0 秒 cadence、至少 0.8 秒音频开始重识别截至当前的累积音频；结果只更新浮窗。松开后立即禁止新的 preview 调度和发布，再由同一模型识别不分段的完整录音 final。

每轮录音有递增 session ID。overlay 忽略不属于当前 session 的 partial、finalizing、committed 和 dismiss，防止旧任务覆盖新一轮浮窗。

## 识别热词

热词窗口和快捷键窗口共用设置子进程的启动与退出逻辑。设置期间暂停新录音。保存时校验模型支持的汉字、英文字母和空格，忽略空行与重复词条，原子写入同目录的 UTF-8 文件 `hotwords.txt`。保存成功后主进程重新读取。直接修改该文件需重启，文件缺失或为空时采用默认贪心解码。

首次启用和清空时，`OfflineAsr.set_hotwords` 在识别锁内切换解码器。非空词表使用六条候选路径的 `modified_beam_search`。热词按汉字切分，保留英文单词边界。X-ASR 的汉字词元带有词首标记，加载时由 `tokens.txt` 按词元顺序近似生成临时 BPE 词表，构造识别器后即清理。后续增删词条只更新每次创建识别流传入的热词，无需重载模型。热词影响解码概率，可能影响其他词并增加 CPU 耗时。

可选纠错格式为 `正确词 = 错写一, 错写二`。只有左侧参与模型解码。预览和最终文本在解码后按用户显式指定的错写做一次替换，英文匹配忽略大小写并检查单词边界。用双引号包围的错写仅在整段文本匹配时纠正，忽略尾部常用标点。删除等号和右侧内容即可保留热词并关闭该项纠错。

## 英文缩写

预览和最终输入共用 `tidy_transcript`。先清理全角标点后的空格，再执行自定义纠错，最后去掉相邻大写单字母之间的空格。例如 `用A I做 A S R` 会变成 `用AI做 ASR`。按 ASCII 判断单词边界，紧邻汉字时仍可合并，英文单词、数字和下划线内的字母不会单独参与。标点和换行会隔开两组字母。

## 数据与线程边界

```text
右 Ctrl 按下沿
  → 保存 foreground HWND
  → 创建 bounded PCM buffer 与 session ID
  → 启动麦克风并显示 overlay
  → PortAudio callback 复制 PCM chunk 到 SimpleQueue
  → capture worker 追加 PCM
  → preview worker 按 1–2 秒自适应 deadline 取得累积快照
  → static X-ASR 产生 pseudo-streaming preview
  → overlay 保留新旧 hypothesis 公共前缀，约 45ms/字展开新后缀

右 Ctrl 松开沿
  → recording_done 在线性化边界阻止新 preview/迟到发布
  → 停止并关闭麦克风 stream
  → chunk sentinel 结束 capture worker
  → consumer 检查错误、最短时长和 PCM 上限
  → final priority 识别完整 PCM
  → 更新 overlay 并恢复 target HWND
  → paste 或 Unicode SendInput 恰好一次
  → 可选 Enter 和 committed 动画
```

`RecognitionPriorityGate` 保证同一时刻只有一个 sherpa decode；等待中的 final 会越过等待中的 preview。preview 以上次 decode 耗时的两倍作为下次间隔，夹在 1–2 秒内；调度使用 monotonic deadline，超时轮次直接跳过，不会排队或并发补算。static offline decode 本身不支持中途取消，所以松键时 active preview 可以完成计算；仍在等待 gate 的 preview 则轮询 `recording_done` 并在取得 recognizer 前退出，避免连续 session 积累过期推理。`recording_done` 与 partial publication 共用 `preview_lock`，迟到结果不会再显示；final 始终不可取消并保持优先。没有第二模型、子进程 IPC、fallback 或 GPU 状态。

Windows 启动时，进程通过 `ProcessPowerThrottling` 显式关闭 execution-speed throttling，避免后台托盘进程被 EcoQoS 调度到节能核心；调用失败时仅记录日志并继续启动。每次 preview/final 记录 recognition gate、native decode 与 total 耗时，便于区分调度等待和模型计算。

preview 和 final 在进入 recognizer 前共用 no-speech gate：先把 PCM 划成 20 ms 帧，要求至少 120 ms 超过保守绝对能量下限；WebRTC VAD 判定达到持续时长且帧能量具有语音动态时放行。对 WebRTC VAD 可能漏掉的安静持续元音，只在 80–300 Hz 基频及其二次谐波同时显著时保守放行。纯静音、稳定白噪/有色风扇噪声、50/60 Hz 电噪、稳态单频音和短促点击不会触发模型、浮窗文字或注入；合格语音仍沿用原 recognition 路径。阈值位于 `config.toml [recognition]`，便于特殊麦克风调整。

单轮模型或剪贴板异常不会杀死常驻 consumer。短于 `behavior.min_seconds`、超过 120 秒 PCM 上限或空 final 的录音会被丢弃。幂等 cleanup 设置 stop flag/recording_done、停止 stream、发送 capture sentinel、限时 join worker，最后关闭 overlay UI thread。

## 浮窗与注入边界

`LiquidGlassOverlay` 使用独立 Win32 UI thread、约 60 Hz 的 `WM_TIMER` 与 per-pixel-alpha layered window；Win32 timer tick 在 UI thread 忙碌时会合并，不会像独立 producer 的 `PostMessageW` 那样积累过期帧。窗口保持 topmost、click-through、no-activate，不夺取输入焦点。partial 只更新目标文本，timer 约每 45ms 显示一个新字符；ASR 修订时只回退到公共前缀，finalizing 则立即显示完整 final。auto theme 读取 Windows `AppsUseLightTheme`。文字保持单行、最大 440 DIP，溢出时以二分查找定位可见尾部，避免长文本每帧逐字符测宽。

preview 从不编辑目标应用。consumer 取得模型自带标点的 final 后验证并恢复录音开始时保存的 HWND，只有恢复成功才调用 `inject.paste_text` 或 `inject.type_unicode`；目标无效时 dismiss 并放弃注入。

## See Also

- [项目全景](../overview.md) — 定位、组件和交付边界。
- [ASR benchmark](../operations/asr-benchmark.md) — static baseline 指标与历史选型依据。
