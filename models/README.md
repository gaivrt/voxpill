# Models

VoxPill uses one Apache-2.0 licensed INT8 ONNX model with sherpa-onnx: the X-ASR
Chinese/English Zipformer transducer, which emits punctuation and casing itself.
All files live in `asr/`:

| File | Bytes | SHA-256 |
|---|---:|---|
| `encoder-epoch-99-avg-1.int8.onnx` | 161,744,450 | `fe0198b52626f2a1012ebb6d6a7259c5137c4c964f3a524135e353f4687b5d14` |
| `decoder-epoch-99-avg-1.onnx` | 11,309,084 | `a9fe7c320337e6f510809c028a8accf074d45f42aab852e2d29830babc41a3f9` |
| `joiner-epoch-99-avg-1.int8.onnx` | 2,581,422 | `aedb7fa697b2ab43f20499826fff7c997eea7d67db77be97769aeeeb726e63b3` |
| `tokens.txt` | 58,806 | `b818a60878b9aae978cbb8ad594acbd403d76d1af2e31ef4197c84e2dbdba27c` |

Sources:

- https://huggingface.co/csukuangfj2/sherpa-onnx-x-asr-zipformer-transducer-zh-en-punct-int8-2026-06-03
- Upstream project: https://github.com/Gilgamesh-J/X-ASR
