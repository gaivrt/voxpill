import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

from asr import AsrPipeline, OfflineAsr
from hotwords import compile_corrections, encode_hotwords, hotword_vocab, load_hotwords, parse_hotwords, save_hotwords


class HotwordSettingsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "hotwords.txt"
        self.tokens = Path(temp.name) / "tokens.txt"
        self.tokens.write_text("▁陈 1\n▁雨 2\n▁馨 3\nV 4\no 5\nx 6\n", encoding="utf-8")

    def test_missing_empty_and_clear_disable_bias(self):
        self.assertEqual(load_hotwords(self.path, self.tokens), ())
        save_hotwords(self.path, "陈雨馨", self.tokens)
        save_hotwords(self.path, "\n   ", self.tokens)
        self.assertEqual(load_hotwords(self.path, self.tokens), ())

    def test_bom_multiline_paste_deduplicates_and_preserves_case(self):
        self.path.write_text("  陈雨馨\n\nVox   Vox \n 陈雨馨\n", encoding="utf-8-sig")
        self.assertEqual(load_hotwords(self.path, self.tokens), ("陈雨馨", "Vox Vox"))
        save_hotwords(self.path, "陈雨馨\nVox\nVox\n", self.tokens)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "陈雨馨\nVox\n")

    def test_unknown_han_digits_and_decoder_syntax_cannot_damage_list(self):
        save_hotwords(self.path, "陈雨馨", self.tokens)
        for bad in ("陈雨欣", "Vox2", "Vox/Vox", "Vox :9", "Vox#2", "<unk>", "Vox\x00"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "第 3 行"):
                save_hotwords(self.path, "Vox\n\n" + bad, self.tokens)
        self.assertEqual(load_hotwords(self.path, self.tokens), ("陈雨馨",))

    def test_write_failure_keeps_original(self):
        self.path.write_text("Vox", encoding="utf-8")
        with patch("app_paths.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            save_hotwords(self.path, "陈雨馨", self.tokens)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "Vox")
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_x_asr_word_boundaries_and_vocab_lifetime(self):
        words = parse_hotwords("陈雨馨\nVox陈雨\nVox  Vox", self.tokens)
        self.assertEqual(encode_hotwords(words), "陈 雨 馨/Vox 陈 雨/Vox Vox")
        with hotword_vocab(self.tokens) as vocab:
            self.assertIn("▁馨\t-3\n", Path(vocab).read_text(encoding="utf-8"))
        self.assertFalse(Path(vocab).exists())

    def test_optional_alternatives_do_not_enter_the_decoder(self):
        words = parse_hotwords("Vox\nVox ＝ ox，陈雨\n陈雨馨", self.tokens)
        self.assertEqual(words, ("Vox = ox, 陈雨", "陈雨馨"))
        self.assertEqual(encode_hotwords(words), "Vox/陈 雨 馨")
        correct = compile_corrections(words)
        self.assertEqual(correct("Ox, Vox, xox, 陈雨"), "Vox, Vox, xox, Vox")
        for invalid in ("Vox =", "= Vox", "ox = 陈雨\nVox = 陈雨"):
            with self.assertRaises(ValueError):
                parse_hotwords(invalid, self.tokens)

    def test_context_does_not_replace_standalone_word(self):
        correct = compile_corrections(("Brand = Brend", "Brand Editor = Cloud Editor"))
        self.assertEqual(correct("Cloud, cloud editor, Cloudy, Brend"), "Cloud, Brand Editor, Cloudy, Brand")
        self.assertIsNone(compile_corrections(("Brand",)))

    def test_quoted_alternative_only_matches_whole_utterance(self):
        words = parse_hotwords('Vox = “ox”, "陈雨"', self.tokens)
        correct = compile_corrections(words)
        self.assertEqual(correct("Ox."), "Vox.")
        self.assertEqual(correct("陈雨！"), "Vox！")
        self.assertEqual(correct("An ox."), "An ox.")
        self.assertEqual(correct("陈雨馨"), "陈雨馨")
        self.assertEqual(encode_hotwords(words), "Vox")
        for bad in ('Vox = ""', 'Vox = "ox', '"Vox" = ox'):
            with self.assertRaises(ValueError):
                parse_hotwords(bad, self.tokens)


class HotwordRecognitionTest(unittest.TestCase):
    def test_spaced_aliases_match_before_joining_other_initials(self):
        recognizer = MagicMock()
        recognizer.create_stream.return_value.result.text = "使用 R A G， 对比 A S R。"
        engine = OfflineAsr(
            loader=MagicMock(return_value=AsrPipeline(recognizer, "检 索")),
            hotwords=("检索 = R A G",),
        )
        expected = "使用 检索，对比 ASR。"
        self.assertEqual(engine.recognize(b"", priority="preview"), expected)
        self.assertEqual(engine.recognize(b"", on_timing=lambda _: None), expected)

    def test_only_mode_changes_reload_and_both_paths_pass_hotwords_to_decoder(self):
        loads = []

        def loader(base_dir, say, *, hotwords=""):
            recognizer = MagicMock()
            recognizer.create_stream.return_value.result.text = "听写原文"
            loads.append(recognizer)
            return AsrPipeline(recognizer, hotwords)

        engine = OfflineAsr(loader=loader)
        engine.recognize(b"")
        engine.set_hotwords(("陈雨馨", "VoxPill"))
        engine.recognize(b"", priority="preview")
        engine.recognize(b"", on_timing=lambda timing: None)
        engine.set_hotwords(("林皓宇",))
        self.assertEqual(engine.recognize(b""), "听写原文")
        engine.set_hotwords(())
        engine.recognize(b"")
        self.assertEqual(len(loads), 3)
        loads[0].create_stream.assert_called_once_with(hotwords=None)
        self.assertEqual(loads[1].create_stream.call_args_list, [
            call(hotwords="陈 雨 馨/VoxPill"), call(hotwords="陈 雨 馨/VoxPill"),
            call(hotwords="林 皓 宇"),
        ])
        loads[2].create_stream.assert_called_once_with(hotwords=None)

    def test_failed_mode_switch_preserves_previous_recognizer(self):
        recognizer = MagicMock()
        recognizer.create_stream.return_value.result.text = "ok"
        loader = MagicMock(side_effect=[AsrPipeline(recognizer, "陈 雨 馨"), OSError()])
        engine = OfflineAsr(loader=loader, hotwords=("陈雨馨",))
        with self.assertRaises(OSError):
            engine.set_hotwords(())
        self.assertEqual(engine.recognize(b""), "ok")
        recognizer.create_stream.assert_called_once_with(hotwords="陈 雨 馨")
