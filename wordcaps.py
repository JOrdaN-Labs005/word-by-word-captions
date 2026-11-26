#!/usr/bin/env python3
"""wordcaps: free, offline word-by-word captions for talking videos.

Turns word timestamps from Whisper (openai-whisper, faster-whisper or WhisperX
JSON) into an ASS subtitle file where each word lights up as it is spoken, and
optionally burns it into the video with ffmpeg. Nothing leaves your computer.

  python3 wordcaps.py talk.json -o talk.ass
  python3 wordcaps.py talk.json --video talk.mp4 --burn talk-captioned.mp4
  python3 wordcaps.py --transcribe talk.mp4 --burn talk-captioned.mp4   # needs faster-whisper

MIT licence. Made by Jordan Labs Ltd, the makers of Burncaps (https://burncaps.app),
which does the same thing in a browser with no install.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

__version__ = "0.1.0"

# name: (font, size as share of height, text colour, active word colour, outline, uppercase, active scale %)
STYLES = {
    "pop":      ("Arial Black", 0.040, "FFFFFF", "3CF9FB", 7, True, 112),   # yellow active word (BGR hex)
    "clean":    ("Arial",       0.036, "FFFFFF", "3AB0FF", 4, False, 100),  # amber active word
    "karaoke":  ("Arial",       0.038, "808080", "FFFFFF", 4, False, 100),  # grey words fill white
    "subtitle": ("Arial",       0.036, "FFFFFF", "FFFFFF", 3, False, 100),  # plain, no highlight
}


def load_words(path):
    """Read word timings from Whisper-style JSON. Returns [(word, start, end)]."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    words = []
    if isinstance(data, dict) and isinstance(data.get("words"), list):
        raw = data["words"]
    else:
        segs = data.get("segments", []) if isinstance(data, dict) else data
        raw = [w for s in segs for w in (s.get("words") or [])]
    for w in raw:
        text = (w.get("word") or w.get("text") or "").strip()
        if not text or w.get("start") is None or w.get("end") is None:
            continue
        words.append((text, float(w["start"]), float(w["end"])))
    if not words:
        sys.exit("wordcaps: no word timestamps found. Run Whisper with word timestamps "
                 "(openai-whisper: --word_timestamps True --output_format json).")
    return words


def transcribe(video, model_size):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("wordcaps: --transcribe needs faster-whisper (pip install faster-whisper), "
                 "or pass a Whisper JSON file instead.")
    model = WhisperModel(model_size, device="auto", compute_type="auto")
    segments, _ = model.transcribe(video, word_timestamps=True, vad_filter=True)
    return [(w.word.strip(), w.start, w.end) for s in segments for w in (s.words or []) if w.word.strip()]


def group_words(words, max_words=3, max_chars=18, gap=0.5):
    """Split words into short caption lines: a few words, broken at pauses and full stops."""
    lines, cur = [], []
    for i, w in enumerate(words):
        if cur:
            chars = sum(len(x[0]) + 1 for x in cur) + len(w[0])
            if len(cur) >= max_words or chars > max_chars or w[1] - cur[-1][2] > gap or re.search(r"[.!?]$", cur[-1][0]):
                lines.append(cur)
                cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def ts(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_escape(text):
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def build_ass(words, style="pop", width=1080, height=1920, max_words=3, position=0.70):
    font, size, base, hot, outline, upper, scale = STYLES[style]
    fs = round(height * size) if height > width else round(height * size * 1.5)
    margin_v = round(height * (1 - position))
    # ASS karaoke fills from SecondaryColour (not yet sung) to PrimaryColour (sung)
    primary, secondary = (hot, base) if style == "karaoke" else (base, hot)
    head = f"""[Script Info]
; Made by wordcaps {__version__} (https://github.com/JOrdaN-Labs005/word-by-word-captions)
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,{font},{fs},&H00{primary},&H00{secondary},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},0,2,{round(width*0.08)},{round(width*0.08)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    lines = group_words(words, max_words=max_words)
    for n, line in enumerate(lines):
        start = line[0][1]
        # hold the line until the next one starts (or a short beat after its last word)
        nxt = lines[n + 1][0][1] if n + 1 < len(lines) else line[-1][2] + 0.6
        end = min(nxt, line[-1][2] + 0.6)
        texts = [ass_escape(w[0].upper() if upper else w[0]) for w in line]
        if style == "karaoke":
            parts = []
            for i, w in enumerate(line):
                nxt_start = line[i + 1][1] if i + 1 < len(line) else w[2]
                cs = max(1, round((nxt_start - w[1]) * 100))
                parts.append(f"{{\\kf{cs}}}{texts[i]}")
            lead = max(0, round((line[0][1] - start) * 100))
            events.append(f"Dialogue: 0,{ts(start)},{ts(end)},Word,,0,0,0,,{{\\k{lead}}}" + " ".join(parts))
            continue
        if style == "subtitle":
            events.append(f"Dialogue: 0,{ts(start)},{ts(end)},Word,,0,0,0,," + " ".join(texts))
            continue
        # pop / clean: one event per spoken word, that word coloured (and scaled)
        for i, w in enumerate(line):
            w_start = w[1]
            w_end = line[i + 1][1] if i + 1 < len(line) else end
            shown = []
            for j, t in enumerate(texts):
                if j == i:
                    shown.append(f"{{\\c&H{hot}&\\fscx{scale}\\fscy{scale}}}{t}{{\\c&H{base}&\\fscx100\\fscy100}}")
                else:
                    shown.append(t)
            events.append(f"Dialogue: 0,{ts(w_start)},{ts(w_end)},Word,,0,0,0,," + " ".join(shown))
    return head + "\n".join(events) + "\n"


def build_srt(words, max_words=3):
    out = []
    def st(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    for n, line in enumerate(group_words(words, max_words=max_words), 1):
        out.append(f"{n}\n{st(line[0][1])} --> {st(line[-1][2])}\n{' '.join(w[0] for w in line)}\n")
    return "\n".join(out)


def video_size(video):
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:stream_side_data=rotation", "-of", "json", video],
                       capture_output=True, text=True)
    try:
        s = json.loads(r.stdout)["streams"][0]
        w, h = int(s["width"]), int(s["height"])
        rot = abs(int(next((d.get("rotation", 0) for d in s.get("side_data_list", [])), 0)))
        return (h, w) if rot in (90, 270) else (w, h)
    except (KeyError, IndexError, ValueError):
        return None


def burn(video, ass_path, out):
    if not shutil.which("ffmpeg"):
        sys.exit("wordcaps: ffmpeg not found on PATH.")
    esc = ass_path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", video,
           "-vf", f"ass='{esc}'", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
           "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit("wordcaps: ffmpeg failed. Your ffmpeg needs libass (the 'ass' filter): "
                 "check with  ffmpeg -filters | grep ass")


def main(argv=None):
    p = argparse.ArgumentParser(prog="wordcaps", description="Offline word-by-word captions from Whisper word timestamps.")
    p.add_argument("words", nargs="?", help="Whisper JSON with word timestamps")
    p.add_argument("-o", "--out", help="ASS file to write (default: next to the input)")
    p.add_argument("--video", help="the video, to match its size (and to burn)")
    p.add_argument("--burn", metavar="OUT.mp4", help="burn the captions into the video with ffmpeg")
    p.add_argument("--srt", metavar="OUT.srt", help="also write the caption lines as SRT")
    p.add_argument("--style", choices=sorted(STYLES), default="pop")
    p.add_argument("--words-per-line", type=int, default=3)
    p.add_argument("--position", type=float, default=0.70, help="caption height, 0 top to 1 bottom (default 0.70)")
    p.add_argument("--transcribe", metavar="VIDEO", help="transcribe VIDEO locally with faster-whisper first")
    p.add_argument("--model", default="small", help="faster-whisper model for --transcribe (default small)")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    if a.transcribe:
        a.video = a.video or a.transcribe
        words = transcribe(a.transcribe, a.model)
    elif a.words:
        words = load_words(a.words)
    else:
        p.error("give a Whisper JSON file, or --transcribe VIDEO")
    if a.burn and not a.video:
        p.error("--burn needs --video")

    width, height = (video_size(a.video) if a.video else None) or (1080, 1920)
    ass = build_ass(words, a.style, width, height, a.words_per_line, a.position)
    base = a.words or a.transcribe
    out = a.out or os.path.splitext(base)[0] + ".ass"
    with open(out, "w", encoding="utf-8") as f:
        f.write(ass)
    print(f"wordcaps: {len(words)} words -> {out} ({width}x{height}, style {a.style})")
    if a.srt:
        with open(a.srt, "w", encoding="utf-8") as f:
            f.write(build_srt(words, a.words_per_line))
        print(f"wordcaps: SRT -> {a.srt}")
    if a.burn:
        burn(a.video, out, a.burn)
        print(f"wordcaps: burned -> {a.burn}")


if __name__ == "__main__":
    main()
