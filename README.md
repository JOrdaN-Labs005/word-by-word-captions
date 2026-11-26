# Word-by-word captions, free and offline (Whisper + ffmpeg)

[![test](https://github.com/JOrdaN-Labs005/word-by-word-captions/actions/workflows/test.yml/badge.svg)](https://github.com/JOrdaN-Labs005/word-by-word-captions/actions/workflows/test.yml)
![licence: MIT](https://img.shields.io/badge/licence-MIT-blue)

`wordcaps` turns Whisper word timestamps into **animated word-by-word captions** (the style used on Shorts, Reels and TikTok, where each word lights up as it is spoken) and burns them into your video with ffmpeg. One Python file, no dependencies, **no upload, no watermark, no account**. Everything runs on your own computer.

![A 9:16 frame with three words of caption, the spoken word in yellow](docs/preview-pop.png)

## Why

Most viewers watch short videos with the sound off, so the words need to be in the picture. Online caption editors want your video file on their servers, and their free plans usually add a watermark. If you already run Whisper locally (or are happy to), you have everything needed for word-level captions: Whisper gives every word a start and end time. This script does the last step, turning those times into styled captions and a finished MP4.

## Quick start

```bash
# 1. Transcribe with word timestamps (any one of these)
whisper talk.mp4 --word_timestamps True --output_format json      # openai-whisper
# or: whisperx talk.mp4 --output_format json                      # WhisperX
# or let wordcaps call faster-whisper for you (pip install faster-whisper), see below

# 2. Make the captions and burn them in
python3 wordcaps.py talk.json --video talk.mp4 --burn talk-captioned.mp4
```

All in one step, if `faster-whisper` is installed:

```bash
python3 wordcaps.py --transcribe talk.mp4 --burn talk-captioned.mp4 --model small
```

Only want the subtitle files (to edit them, or upload them to YouTube)?

```bash
python3 wordcaps.py talk.json --video talk.mp4 -o talk.ass --srt talk.srt
```

## Styles

| `--style` | What it looks like |
|---|---|
| `pop` (default) | Bold uppercase, three words a line, the spoken word in yellow and slightly larger |
| `clean` | Sentence case, the spoken word in amber, for long talking videos |
| `karaoke` | Grey words fill with white as they are spoken (ASS `\kf`) |
| `subtitle` | Plain lines, no highlight |

Other options: `--words-per-line 3`, `--position 0.70` (0 is the top of the frame, 1 the bottom). The caption size follows the video: `--video` reads its width and height (rotation included) with ffprobe, so vertical and landscape both work.

## Requirements

- Python 3.8 or newer (standard library only)
- ffmpeg built with **libass** for `--burn`. Check with `ffmpeg -filters | grep ass`. Most Linux packages and the Windows builds from gyan.dev include it; if yours does not, write the `.ass` file and burn it with any ffmpeg that has libass, or open it in a player such as mpv or VLC.
- Optional: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for `--transcribe`

## Input formats

Any JSON with word timings in the Whisper shape: `segments[].words[]` with `word`, `start` and `end` (openai-whisper, faster-whisper, WhisperX, stable-ts), or a top-level `words` list with `text` or `word`. See [`examples/sample.json`](examples/sample.json).

## How it works

1. **Read** every word with its start and end time.
2. **Group** words into short lines: at most three words (or 18 characters), a new line after a pause longer than half a second, and never across a full stop.
3. **Write** an ASS subtitle file sized to the video. For `pop` and `clean` there is one event per spoken word, so exactly one word is highlighted at a time and events never overlap. For `karaoke` there is one event per line with `\kf` fill times taken from the word timings.
4. **Burn** with ffmpeg's `ass` filter (libx264, CRF 18, the sound copied untouched).

The tests in `tests/` check the parsing, the line breaks and the timing; the CI job burns a real 9:16 video on Ubuntu and checks that the caption is drawn.

## No install? The browser version

This script is by the makers of [Burncaps](https://burncaps.app/?utm_source=github&utm_medium=wordcaps), which does the same job in a web browser with 60 caption styles, a script you can correct word by word, and AI clips from long videos. In Burncaps the video file stays in your browser and is never uploaded; the sound goes to its speech service to be transcribed. Its free plan is 2 videos every 30 days with no watermark and no sign-up. Use whichever fits: this script if you want everything local and scriptable, Burncaps if you want styles and clips without installing anything.

## Licence

MIT, see [LICENSE](LICENSE). Made by Jordan Labs Ltd. Issues and pull requests welcome.
