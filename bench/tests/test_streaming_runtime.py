from __future__ import annotations

import tomllib
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from asr import ASR_MODEL_FILES
from hotkey import HotkeyGate
from overlay import (
    adaptive_layout,
    adaptive_width,
    display_text,
    ease_in_out_cubic,
    ease_out_quint,
    expanded_layout,
    OverlayLayout,
    overlay_palette,
    reconcile_partial_text,
    reveal_next_character,
    visual_units,
    LiquidGlassOverlay,
)


ROOT = Path(__file__).resolve().parents[2]


class StreamingRuntimeTest(unittest.TestCase):
    def test_mouse_click_pulses_do_not_start_hotkey(self):
        gate = HotkeyGate(stable_seconds=0.06, mouse_guard_seconds=0.12)
        events = [
            (0.00, False, True),
            (0.02, True, False),
            (0.04, False, True),
            (0.06, True, False),
            (0.08, False, False),
            (0.20, False, False),
        ]
        self.assertEqual(
            [gate.update(at, key, left) for at, key, left in events],
            [None] * len(events),
        )

    def test_stable_hotkey_starts_and_release_stops(self):
        gate = HotkeyGate(stable_seconds=0.06, mouse_guard_seconds=0.12)
        self.assertIsNone(gate.update(1.00, True, False))
        self.assertIsNone(gate.update(1.04, True, False))
        self.assertEqual(gate.update(1.06, True, False), "start")
        self.assertIsNone(gate.update(1.08, True, False))
        self.assertEqual(gate.update(1.10, False, False), "stop")

    def test_overlay_animation_curves_and_text_tail(self):
        self.assertEqual(ease_out_quint(0), 0)
        self.assertEqual(ease_out_quint(1), 1)
        self.assertEqual(ease_in_out_cubic(0), 0)
        self.assertEqual(ease_in_out_cubic(1), 1)
        self.assertEqual(display_text("a\n  b"), "a b")
        self.assertEqual(reconcile_partial_text("今天天气", "今天真好"), "今天")
        self.assertEqual(reveal_next_character("今天", "今天真好"), "今天真")
        self.assertEqual(reveal_next_character("今天天气", "今天真好"), "今天真")
        self.assertEqual(adaptive_width(""), 36)
        self.assertLess(adaptive_width("short"), adaptive_width("这是一段逐渐变长的中文 partial"))
        self.assertLessEqual(adaptive_width("x" * 500), 440)
        self.assertEqual(adaptive_layout("short").lines, 1)
        self.assertEqual(adaptive_layout("中" * 100), OverlayLayout(440, 40, 1))
        grown = expanded_layout(OverlayLayout(440, 40, 1), "short")
        self.assertEqual(grown, OverlayLayout(440, 40, 1))
        self.assertEqual(overlay_palette(True)[0], (0, 0, 0))
        self.assertEqual(overlay_palette(False)[0], (250, 249, 245))
        self.assertEqual(overlay_palette(False)[2], (80, 75, 65, 32))

    def test_long_overlay_text_finds_the_same_suffix_with_bounded_measurements(self):
        class FixedWidthDraw:
            def __init__(self):
                self.calls = 0

            def textlength(self, text, font=None):
                del font
                self.calls += 1
                return len(text) * 10

        text = "x" * 200
        draw = FixedWidthDraw()
        overlay = object.__new__(LiquidGlassOverlay)

        fitted = overlay._fit_single_line(text, draw, None, 100)

        self.assertEqual(fitted, "…" + "x" * 9)
        self.assertLessEqual(draw.calls, 10)

    def test_default_hotkey_and_pseudo_streaming_config(self):
        config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["hotkey"]["key"], "ctrl_r")
        self.assertEqual(config["overlay"]["theme"], "auto")
        self.assertEqual(config["recognition"]["max_audio_seconds"], 120.0)
        self.assertEqual(config["recognition"]["preview_interval_seconds"], 1.0)
        self.assertEqual(config["recognition"]["preview_max_interval_seconds"], 2.0)
        self.assertEqual(config["recognition"]["preview_min_seconds"], 0.8)
        self.assertEqual(config["recognition"]["preview_max_audio_seconds"], 30.0)
        self.assertEqual(config["recognition"]["activity_rms_floor"], 50.0)
        self.assertEqual(config["recognition"]["activity_min_seconds"], 0.12)
        self.assertEqual(config["recognition"]["activity_vad_mode"], 2)
        for name in ASR_MODEL_FILES:
            self.assertTrue((ROOT / "models" / "asr" / name).is_file())

    def test_production_runtime_and_portable_exclude_streaming_paraformer(self):
        main_source = (ROOT / "main.py").read_text(encoding="utf-8")
        spec = (ROOT / "voicekey.spec").read_text(encoding="utf-8")
        build = (ROOT / "build-portable.bat").read_text(encoding="utf-8")
        release_build = (ROOT / "scripts" / "build-release.ps1").read_text(
            encoding="utf-8"
        )
        packaging = spec + build + release_build

        self.assertNotIn("load_streaming_asr", main_source)
        self.assertNotIn("create_streaming_session", main_source)
        self.assertNotIn("qwen", main_source.lower())
        self.assertNotIn("torch", main_source.lower())
        self.assertIn("OfflineAsr(RESOURCE_DIR, say)", main_source)
        self.assertIn('priority="final"', main_source)
        self.assertIn("enable_high_qos(say)", main_source)
        self.assertNotIn("asr-streaming", packaging)
        self.assertNotIn("qwen_final", packaging)
        self.assertIn("models/asr", spec)
        self.assertIn("hookspath=['packaging/pyinstaller-hooks']", spec)
        vad_hook = (
            ROOT / "packaging" / "pyinstaller-hooks" / "hook-webrtcvad.py"
        ).read_text(encoding="utf-8")
        self.assertIn('copy_metadata("webrtcvad-wheels")', vad_hook)
        self.assertIn("scripts\\build-release.ps1", build)
        self.assertIn("voicekey.spec", release_build)

    def test_overlay_frame_ticks_use_coalescing_windows_timer(self):
        source = (ROOT / "overlay.py").read_text(encoding="utf-8")
        self.assertIn("user32.SetTimer(hwnd", source)
        self.assertIn("user32.KillTimer(hwnd", source)
        self.assertNotIn("PostMessageW(hwnd, 0x8001", source)

    @patch("overlay.input_anchor", return_value=(100, 100, "cursor"))
    @patch("overlay.dpi_scale_at", return_value=1.0)
    def test_overlay_reasserts_topmost_without_focus_on_each_show(self, _dpi, _anchor):
        glass = object.__new__(LiquidGlassOverlay)
        glass._init_visual_state(theme="light")
        glass._target_geometry = Mock(return_value=(100, 100, 36, 36))
        user32 = Mock()
        for session in (1, 2):
            glass._commands.put(("show", session, ""))
            glass._commands.put(("partial", session, "字幕"))
            glass._drain(42, user32)
        # HWND_TOPMOST with NOSIZE, NOMOVE, NOACTIVATE and SHOWWINDOW.
        show = call(42, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)
        self.assertEqual(user32.SetWindowPos.call_args_list, [show, show])

    def test_release_version_metadata_agrees(self):
        version = tomllib.loads(
            (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]["version"]
        numeric_version = tuple(int(part) for part in version.split(".")) + (0,)
        version_info = (ROOT / "packaging/version_info.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn(f"filevers={numeric_version}", version_info)
        self.assertIn(f"prodvers={numeric_version}", version_info)
        for relative_path in (
            "packaging/version_info.txt",
            "installer/VoxPill.iss",
            "README.md",
        ):
            metadata = (ROOT / relative_path).read_text(encoding="utf-8")
            self.assertIn(version, metadata, relative_path)


if __name__ == "__main__":
    unittest.main()
