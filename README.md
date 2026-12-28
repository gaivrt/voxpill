<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/voxpill-icon-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/voxpill-icon-light.svg">
    <img src="docs/assets/voxpill-icon-light.svg" alt="VoxPill icon" width="88" height="88">
  </picture>
</p>

<h1 align="center">VoxPill</h1>

## 下载与安装

**[点这里下载 Windows 安装包（推荐）](https://github.com/gaivrt/voxpill/releases/download/v1.4.3/VoxPill-1.4.3-setup.exe)** · 适用于 64 位 Windows 10 / 11，约 150 MB

1. **安装**　下载完成后，打开电脑的「下载」文件夹，双击 `VoxPill-1.4.3-setup.exe`，按提示安装。安装包里已经带了语音识别模型，不用装 Python，也不用敲命令。
2. **启动**　安装最后一步，勾选「启动 VoxPill」，点击「完成」。如果没勾选，也可以从「开始」菜单里搜索并打开 **VoxPill**。
3. **试一句**　打开记事本，点一下空白处，按住键盘**右边的 Ctrl 键**说「今天天气真好」，松开手，文字就会出现在记事本里。用在聊天框里时，默认不会自动发送。

不想安装？可以[下载 Windows 免安装版](https://github.com/gaivrt/voxpill/releases/download/v1.4.3/VoxPill-1.4.3-portable.zip)，右键点击压缩包，选择「全部解压」，再打开解压后的文件夹，双击 `VoxPill.exe`。

<details>
<summary>用的是 Mac 或 Linux？点这里下载预览版</summary>

- **Mac**　点击屏幕左上角的苹果菜单，选择「关于本机」。如果显示 Apple M 系列芯片，请[下载 Apple 芯片版](https://github.com/gaivrt/voxpill/releases/download/v1.4.3/VoxPill-1.4.3-darwin-arm64.zip)（macOS 14 及以上）。如果显示 Intel 处理器，请[下载 Intel 版](https://github.com/gaivrt/voxpill/releases/download/v1.4.3/VoxPill-1.4.3-darwin-x86_64.zip)（macOS 15 及以上）。解压后把 VoxPill 拖进「应用程序」，首次使用时按提示授予麦克风和辅助功能权限。
- **Linux**　[下载 Linux x86_64 版](https://github.com/gaivrt/voxpill/releases/download/v1.4.3/VoxPill-1.4.3-linux-x86_64.tar.gz)（仅支持 X11）。按下方 [Quick start](#quick-start) 安装依赖，解压后运行 `./VoxPill/VoxPill`。

</details>

当前版本 v1.4.3 尚未签名，安装时系统可能会提示无法验证发布者。[查看版本说明和校验文件](https://github.com/gaivrt/voxpill/releases/tag/v1.4.3)

> 感谢您的下载与使用，您的支持与信任就是我更新维护这个软件的最大支持。
>
>如果有哪一步我没讲清楚，或者您用着有哪里不顺手，还请[随时在这里告诉我](https://github.com/gaivrt/voxpill/issues/new)。谢谢您愿意花时间帮我把她做得更好！

<p align="center">
  <img src="docs/assets/voxpill-hero.png" alt="VoxPill light and dark voice typing overlay" width="100%">
</p>

**Speak. Release. Typed.**

VoxPill is a lightweight, fully offline push-to-talk typing tool for Windows, with macOS and Linux X11 preview support.
Hold **Right Ctrl**, speak, then release the key to insert the final text into
the window you started from. A compact floating pill displays a pseudo-streaming
preview without stealing focus.

## Highlights

- **CPU-only recognition** — one static INT8 X-ASR Zipformer transducer; no discrete GPU, CUDA, or Torch.
- **Offline by design** — audio never leaves your computer.
- **Personal hotwords** — add names, project names and technical terms to guide both live and final recognition.
- **Pseudo-streaming preview** — accumulated audio is adaptively re-decoded while you speak, then each new hypothesis is revealed character by character.
- **One-model consistency** — preview and final use the same self-punctuating recognizer.
- **Type anywhere** — chat boxes, documents, browsers, editors, and other Windows apps.
- **Focus-safe commit** — the final text returns to the window active when recording began.
- **Floating subtitles on every supported desktop** — no focus stealing, mouse click-through, light/dark themes. Windows retains its native per-pixel animated overlay.

## Demo

<p align="center">
  <img src="docs/assets/voxpill-demo.gif" alt="VoxPill streaming voice typing demo" width="100%">
</p>

## Quick start

### macOS / Linux preview (1.4.3)

Download the matching archive from [GitHub Releases](https://github.com/gaivrt/voxpill/releases).
macOS builds target Apple Silicon (macOS 14+) and Intel (macOS 15+); Linux builds target x86_64, glibc 2.35+ and X11.
Move `VoxPill.app` to Applications on macOS, or extract the Linux archive and run
`./VoxPill/VoxPill` in a terminal. Linux needs `libportaudio2`, `python3-tk` and
`xclip` (`sudo apt install libportaudio2 python3-tk xclip` on Ubuntu).

macOS requires Microphone and Accessibility permission for VoxPill (or the
terminal when running from source); grant Input Monitoring if requested, then
restart. The preview is unsigned/not notarized; approve first launch through
Finder / Privacy & Security. Linux Wayland is currently unsupported.

These platforms support recording, live floating subtitles and final insertion,
with tray/menu-bar controls where available. Subtitles show recording/recognition
status, reveal previews character by character, display the final text and then
retire automatically. They do not take keyboard focus or intercept mouse clicks.
Install a CJK font on Linux if needed (`sudo apt install fonts-noto-cjk` on Ubuntu).
macOS restores the original input window and field before inserting the final
text, and refuses insertion if that target is no longer valid. On Linux, keep
the original window focused until insertion finishes. If the desktop has no supported tray menu,
use terminal mode and Ctrl+C to quit. On Mac, record a hotkey by pressing and
releasing it in settings, with re-record, default and cancel controls; Linux
still accepts names (e.g. `ctrl_r`, `f8`, `ctrl_l+shift_l+space`). Mac key labels
use Control, Option and Command. The Mac menu also offers **登录时启动** (start at login).
Disable that option before removing the app; user settings remain in Application Support.

macOS now shares the Windows pill renderer and animation: the small four-bar
orb, spring expansion, per-character revisions, faster recognition waveform and
shrink/fade exit. See the [Windows-to-Mac acceptance checklist](docs/windows-mac-parity.md)
for the full behavior inventory and verification boundaries.

User config and `voxpill.log` live in `~/Library/Application Support/VoxPill`
on macOS and `${XDG_CONFIG_HOME:-~/.config}/voxpill` on Linux.
From source (Python 3.11+ with Tk installed):

```sh
uv sync
uv run python bench/download_models.py --origin current_x_asr
uv run python main.py
# Build a native package on the target OS:
uv run python scripts/build_release.py
```

### Windows · Run from source（仅供从源码运行的用户）

Requirements: Windows 10/11 x64, Python 3.11+, a microphone, and
[uv](https://docs.astral.sh/uv/getting-started/installation/).

```powershell
git clone https://github.com/gaivrt/voxpill.git
cd voxpill

$env:UV_PROJECT_ENVIRONMENT = ".venv-win"
uv sync
uv run python bench\download_models.py current_x_asr
uv run python -u main.py
```

After setup, `start-voicekey.bat` provides a convenient launcher. The model
download is roughly 170 MiB; weights are intentionally not stored in Git.

## Start with Windows (source installations)

First confirm that `start-voicekey-hidden.vbs` launches VoxPill correctly. Then
press **Win+R**, enter `shell:startup`, and create a shortcut to that VBS file
inside the Startup folder. Create a shortcut to the original file rather than
copying it, because the script locates `start-voicekey.bat` relative to itself.

```powershell
$project = (Get-Location).Path
$startup = [Environment]::GetFolderPath("Startup")
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $startup "VoxPill.lnk"))
$link.TargetPath = "$env:SystemRoot\System32\wscript.exe"
$link.Arguments = '"' + (Join-Path $project "start-voicekey-hidden.vbs") + '"'
$link.WorkingDirectory = $project
$link.Description = "VoxPill offline voice typing"
$link.Save()
```

To disable startup, delete only `VoxPill.lnk` from `shell:startup`.

## Use

```text
Hold Right Ctrl  → recording starts and the live transcript appears
Release          → the full recording is recognized and inserted once
```

VoxPill types text by default; it does not press Enter or send the message.
Recordings shorter than 0.3 seconds are ignored. A mouse guard filters brief
modifier pulses emitted by some mouse drivers.

中文：按住右 Ctrl 说话，松开后文字会自动写入开始录音时的窗口。默认不会自动回车发送。

## Configuration

### Personal hotwords · 自定义识别热词

右键托盘图标 → **设置识别热词…**，在「正确写法」中填写想输入的词。点击「＋ 添加热词」或按回车新增一行，也可直接粘贴多行。最后点击 **保存**。

```text
陈雨馨
VoxPill
向量检索
```

热词会提高预览和最终输入中这些写法的识别概率，仍可能听错。支持模型词表内的汉字、
英文字母和空格。英文请按希望的大小写填写。清空并保存即可恢复默认速度。

如需自动纠错，在「常被识别成」中填写误写，多个写法用逗号分隔。例如左侧填「陈雨馨」，右侧填「陈雨欣」，预览和最终输入都会将「陈雨欣」改为「陈雨馨」。原有词表仍使用 `正确词 = 错写一, 错写二` 格式。
普通词也有其他含义时，可将等号两侧都写成完整短语，缩小替换范围。
给错写加双引号可限制为单独说时才纠正。例如 `陈雨馨 = "陈雨欣"` 会保留句子中的“陈雨欣”。

Enter the preferred phrase in the first column and optional misrecognitions in the second, separated by commas. The file still uses `preferred phrase = alternative, another alternative`.
Only the left side guides recognition. The listed alternatives are replaced in
both preview and final text, ignoring English case and respecting English word boundaries.
Double-quote an alternative to match only the whole utterance, ignoring trailing punctuation.

Open **设置识别热词…** from the tray, enter one phrase per line and click **保存**.
Blank lines and duplicates are ignored. Use the intended capitalization and
Chinese characters supported by the model. The editor flags unsupported
characters, including digits and punctuation, before saving.

Hotwords guide the decoder in both preview and final text. They can change
other words too. A short, specific list works best. A nonempty list enables
beam search, which costs more CPU time. Enabling or clearing the list takes
a few seconds. Subsequent edits reuse the loaded recognizer.

The list stays in `hotwords.txt` next to your user `config.toml`. On desktops
without a tray, edit that UTF-8 file directly and restart. An empty or
missing file keeps the original fast decoder.

### Hotkey · 快捷键

Right-click the VoxPill tray icon → **设置快捷键…**. On Windows, click **更改快捷键**, press a key or combination,
release all keys, then click **保存**. Use **重新录入** to try again or **恢复右 Ctrl**
to restore the default. The selection is saved and takes effect without restarting,
after any current recording ends and the keys are released. Recording is paused
while settings are open. Windows-reserved security shortcuts cannot be captured;
bindings may still trigger shortcuts in other apps during normal use.

中文：右键托盘图标 → **设置快捷键…**。在 Windows 上点击 **更改快捷键**，按下想绑定的键或组合键，全部松开后确认新旧按键，再点击 **保存**。
默认仍为右 Ctrl；支持重新录入、恢复默认和取消，设置会自动记住。

### Other settings

For other settings, edit `config.toml`, then restart VoxPill:

```toml
[hotkey]
key = "ctrl_r"

[overlay]
theme = "auto"  # auto / light / dark

[behavior]
inject_method = "paste"      # paste / unicode
restore_clipboard = false
auto_enter = false
min_seconds = 0.3

[recognition]
preview_interval_seconds = 1.0
preview_max_interval_seconds = 2.0
preview_min_seconds = 0.8
preview_max_audio_seconds = 30.0
max_audio_seconds = 120.0
activity_rms_floor = 50.0
activity_min_seconds = 0.12
activity_vad_mode = 2

[audio]
device = ""                  # empty = Windows default input device
```

Supported single-key hotkeys include left/right Ctrl, Alt, Shift, the grave key,
and F1–F12.

## Models

| Component | Purpose | Approx. size |
|---|---|---:|
| INT8 X-ASR Zipformer transducer | Chinese/English preview and final with punctuation and casing | 168 MiB |

Sources, exact sizes, and SHA-256 values are documented in
[`models/README.md`](models/README.md). The downloader prefers the configured
Hugging Face mirror; pass `--origin` for the canonical source.

## Build the Windows app from source

Download the models, then run:

```powershell
.\build-release.bat
```

The release build creates:

- `dist\release\VoxPill-1.4.3-portable.zip` — unzip and launch
  `VoxPill.exe`; no Python or `uv` is required.
- `dist\release\VoxPill-1.4.3-setup.exe` — per-user installer with a Start
  Menu entry, Windows Search discovery, uninstall support, and an optional
  login-start shortcut (enabled by default).
- `dist\release\SHA256SUMS.txt` — hashes for release verification.

The full release build requires Inno Setup 6 or 7. Run `build-portable.bat` to
build only the portable application and ZIP. The application stays as a
PyInstaller `onedir` bundle because its offline model would otherwise
be unpacked again on every launch.

## Architecture

```text
Right Ctrl gate
  → PortAudio callback queues 16 kHz mono PCM
  → capture worker appends to a bounded buffer
  → one static X-ASR model adaptively re-decodes accumulated audio
  → native no-activate overlay renders previews
  → key release stops preview scheduling and publication
  → the same model recognizes the full recording with final priority
  → original target window is restored (Windows) or checked (macOS/Linux)
  → text is inserted once
```

Audio callbacks only copy PCM. One priority gate serializes recognition; a
waiting final passes any waiting preview, while a release/session lock prevents
late preview text from appearing. The overlay owns a separate Win32 UI thread
and 60 Hz ticker on Windows. macOS and Linux use a native subtitle helper process
so their GUI event loops stay on a main thread alongside the tray. A JSON pipe
carries session-tagged updates; closing VoxPill also closes its subtitle helper.

## Development

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv-win"
uv run python -m unittest discover -s bench\tests -v
```

The personal-corpus benchmark records CER, WER, MER, RTF, load time, and peak
working set. Recordings, weights, results, environments, logs, and builds are
excluded from Git.

On the development Windows machine, the fixed static baseline measured CER
10.60%, WER 20.83%, MER 28.79%, corpus RTF 0.035, about 1.16 seconds load time,
and about 363 MiB peak model-process working set. These are reference values,
not hardware-independent guarantees.

After 14 successful microphone sessions, the full Windows App stabilized at
about 500.3 MiB working set, within its 512 MiB steady-state budget. VoxPill
does not force-trim memory at the cost of the next utterance's latency.

## Acknowledgements

VoxPill is built on [`sherpa-onnx`](https://github.com/k2-fsa/sherpa-onnx) and
the quantized X-ASR model listed in
[`models/README.md`](models/README.md).

## Friends

- [LINUX DO](https://linux.do/) — Where possible begins.
