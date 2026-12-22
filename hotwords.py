"""Local, one-phrase-per-line vocabulary for the bundled X-ASR model."""

from contextlib import contextmanager
from pathlib import Path
import re
import tempfile

from app_paths import atomic_write_text


def parse_hotwords(text: str, tokens: Path) -> tuple[str, ...]:
    if not text.strip():
        return ()
    # X-ASR represents each Chinese character as a separate word (▁字).
    pieces = {line.split()[0] for line in tokens.read_text(encoding="utf-8").splitlines()}
    words = {}
    owners = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        target, sep, raw = line.replace("＝", "=").partition("=")
        word = " ".join(target.split())
        raw = raw.replace("“", '"').replace("”", '"')
        aliases = [" ".join(x.split()) for x in re.split("[,，、]", raw)] if sep else []
        for term in [word, *aliases]:
            key = term.lower()
            if term != word and len(term) >= 2 and term.startswith('"') and term.endswith('"'):
                term = term[1:-1].strip()
            if not term:
                raise ValueError(f"第 {number} 行缺少热词或误识别写法。")
            for char in term:
                if char == " " or (char.isascii() and char.isalpha() and char in pieces):
                    continue
                if "\u4e00" <= char <= "\u9fff" and "▁" + char in pieces:
                    continue
                raise ValueError(f"第 {number} 行的「{char}」不在可用词表中，请改用常用汉字或英文字母。")
            if owners.setdefault(key, word) != word:
                raise ValueError(f"第 {number} 行的「{term}」已用于其他热词。")
        words.setdefault(word, {}).update(dict.fromkeys(aliases))
    return tuple(word + (" = " + ", ".join(aliases) if aliases else "")
                 for word, aliases in words.items())


def load_hotwords(path: Path, tokens: Path) -> tuple[str, ...]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ()
    return parse_hotwords(text, tokens)


def save_hotwords(path: Path, text: str, tokens: Path) -> None:
    words = parse_hotwords(text, tokens)
    atomic_write_text(path, "".join(word + "\n" for word in words))


def encode_hotwords(words: tuple[str, ...]) -> str:
    """Separate Han characters for BPE, preserving Latin words and phrase boundaries."""
    return "/".join(" ".join(re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]", line.partition("=")[0]))
                    for line in words)


def compile_corrections(words: tuple[str, ...]):
    """Match only explicitly listed alternatives, in one pass over decoded text."""
    aliases = {}
    standalone = {}
    for line in words:
        target, sep, variants = line.partition("=")
        if sep:
            for variant in variants.split(","):
                term = variant.strip().lower()
                if term.startswith('"'):
                    standalone[term[1:-1].strip()] = target.strip()
                else:
                    aliases[term] = target.strip()
    if not aliases and not standalone:
        return None
    terms = []
    for term in sorted(aliases, key=len, reverse=True):
        left = r"(?<![a-z0-9_])" if term[0].isascii() else ""
        right = r"(?![a-z0-9_])" if term[-1].isascii() else ""
        terms.append(left + re.escape(term) + right)
    pattern = re.compile("|".join(terms), re.I | re.ASCII) if terms else None

    def correct(text):
        if standalone:
            core = text.rstrip(" \t.,!?。，！？、")
            replacement = standalone.get(core.lower())
            if replacement:
                return replacement + text[len(core):]
        if pattern:
            return pattern.sub(lambda match: aliases[match[0].lower()], text)
        return text

    return correct


@contextmanager
def hotword_vocab(tokens: Path):
    # sherpa's BPE reader needs tab-separated pieces and scores. Approximate
    # merge priority by token rank. The native constructor reads it eagerly.
    with tempfile.TemporaryDirectory() as folder:
        vocab = Path(folder) / "x-asr.vocab"
        lines = tokens.read_text(encoding="utf-8").splitlines()
        vocab.write_text(
            "".join(f"{piece}\t-{rank}\n" for piece, rank in map(str.split, lines)),
            encoding="utf-8",
        )
        yield str(vocab)
