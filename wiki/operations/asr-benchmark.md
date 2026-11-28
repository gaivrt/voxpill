---
title: ASR benchmark
type: workflow
updated: 2026-11-28 19:15
---

# ASR benchmark

## 目的与边界

`bench/` 用固定的 12 条个人录音比较生产模型与候选模型。语料包含中文、英文和句内 code-switch 各四条；全部是 16 kHz mono PCM16 WAV，且都是照稿朗读。模型权重、录音和结果是 ignored local runtime artifacts。

`bench/models.toml` 的 `kind` 经 `benchmark.py` 的 `RECOGNIZER_KINDS` 映射到 `sherpa_onnx.OfflineRecognizer` 工厂（paraformer、sense_voice、fire_red_asr(_ctc)、transducer、funasr_nano、qwen3_asr）。`current_x_asr` 下载到 `models/asr`，是生产模型；其余条目下载到 `bench/model_cache/`，只用于对比。

## 指标

- 中文按 NFKC、去标点与空白后的字符计算 CER。
- 英文按 NFKC、lowercase word 计算 WER；非 Latin hallucination 计 insertion。
- 中英混说按中文字符、英文词的 token 序列计算 MER。
- RTF 是 recognizer decode seconds / audio seconds；load time 单独记录。
- Peak working set 是隔离 benchmark 进程的峰值工作集。

## 2026-11-28 选型结果

Windows、CPU、2 threads、sherpa-onnx 1.13.4、同一语料：

| ID | 模型 | CER | WER | MER | RTF | Peak | Load |
|---|---|---:|---:|---:|---:|---:|---:|
| `paraformer` | INT8 Paraformer 2023-09-14（原生产） | 10.60% | 20.83% | 28.79% | 0.042 | 367 MiB | 1.5 s |
| `sense_voice` | SenseVoice Small 2025-09-09 | 10.60% | 18.06% | 34.85% | 0.046 | 389 MiB | 1.4 s |
| `funasr_nano_ctc` | FunASR-nano CTC 2025-12-17 | 10.60% | 13.89% | 21.21% | 0.049 | 486 MiB | 1.6 s |
| `fire_red_asr2_ctc` | FireRedASR2 CTC 2026-02-25 | 11.26% | 37.50% | 34.85% | 0.324 | 913 MiB | 2.2 s |
| `fire_red_asr2_aed` | FireRedASR2 AED 2026-02-26 | 10.60% | 12.50% | 15.15% | 2.169 | 2551 MiB | 4.7 s |
| `funasr_nano` | FunASR-nano LLM decoder 2025-12-30 | 10.60% | 11.11% | 10.61% | 0.329 | 1903 MiB | 5.6 s |
| `qwen3_asr` | Qwen3-ASR 0.6B 2026-03-25 | 10.60% | 12.50% | 27.27% | 0.408 | 2230 MiB | 4.3 s |
| `current_x_asr` | X-ASR Zipformer transducer + punct 2026-06-03（生产） | 10.60% | 11.11% | 10.61% | 0.025 | 454 MiB | 2.9 s |

读表要点：

- 中文 16 个错字来自录音偏离稿子（多字、换序），除 FireRedASR2 CTC 外所有模型输出逐字相同；这套语料测不出中文差异。
- 错误率之外必须看 hypothesis。`funasr_nano_ctc` 数字优于 Paraformer，但会吞词尾（`dictation`→`dict`、`duplicated`→`duplic`），即兴口述中表现为 `unbelievable`→`unbel`，试用后弃用。
- `fire_red_asr2_ctc` 的英文像丢 token，同源 AED 版正常；未排查是导出还是解码配置问题，其数字不代表模型真实水平。
- `qwen3_asr` 会把句首中文翻成英文并改写内容，不适合听写。
- 语料是朗读稿且每类仅 4 条，结论只说明方向。X-ASR 另经一次即兴口述试用确认无吞词尾，但专有名词（Claude、Codex、ASR）仍常认错，语气词与口误原样输出。

2026-08-10 的历史结论仍成立：true-streaming Paraformer 准确率明显更差；GPU 模型需要约 2 GB VRAM，不符合 CPU-only 目标。

## 工作流

```powershell
uv run python bench\download_models.py current_x_asr
uv run python bench\smoke_models.py current_x_asr
uv run python bench\benchmark.py --model current_x_asr
```

`mixed-product` 录音保留录制时的旧品牌 `Voicekey`，reference 不得随产品名修改。

## See Also

- [项目全景](../overview.md) — 当前生产模型与资源边界。
- [Static Paraformer contract](../contracts/static-paraformer-pseudo-streaming-contract.md) — 被 1.3.1 取代的单模型迁移与验收标准（历史）。
- [ASR benchmark contract](../contracts/asr-benchmark-contract.md) — 固定语料和评分口径。
