import os, sys, json, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import wordcaps

HERE = os.path.dirname(__file__)
SAMPLE = os.path.join(HERE, "..", "examples", "sample.json")

class WordcapsTest(unittest.TestCase):
    def test_loads_openai_whisper_json(self):
        w = wordcaps.load_words(SAMPLE)
        self.assertEqual(w[0][0], "Most")
        self.assertTrue(all(a[1] < a[2] for a in w))

    def test_loads_flat_words_list(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"words": [{"text": "hi", "start": 0, "end": 0.3}]}, f)
        self.assertEqual(wordcaps.load_words(f.name), [("hi", 0.0, 0.3)])

    def test_lines_break_at_full_stop_and_size(self):
        lines = wordcaps.group_words(wordcaps.load_words(SAMPLE), max_words=3)
        self.assertTrue(all(len(l) <= 3 for l in lines))
        for l in lines[:-1]:
            self.assertFalse(any(w[0].endswith(".") for w in l[:-1]), "a full stop must end its line")

    def test_pop_has_one_event_per_word_with_highlight(self):
        words = wordcaps.load_words(SAMPLE)
        ass = wordcaps.build_ass(words, "pop")
        events = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
        self.assertEqual(len(events), len(words))
        self.assertTrue(all("\\c&H3CF9FB&" in e for e in events))
        self.assertIn("PlayResY: 1920", ass)

    def test_karaoke_and_srt(self):
        words = wordcaps.load_words(SAMPLE)
        ass = wordcaps.build_ass(words, "karaoke", 1920, 1080)
        self.assertIn("\\kf", ass)
        self.assertIn("PlayResX: 1920", ass)
        srt = wordcaps.build_srt(words)
        self.assertTrue(srt.startswith("1\n00:00:00,400 --> "))

    def test_no_overlapping_events_in_pop(self):
        words = wordcaps.load_words(SAMPLE)
        ev = [l.split(",")[1:3] for l in wordcaps.build_ass(words, "pop").splitlines() if l.startswith("Dialogue:")]
        def sec(t):
            h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
        for a, b in zip(ev, ev[1:]):
            self.assertLessEqual(sec(a[1]), sec(b[0]) + 0.011)

if __name__ == "__main__":
    unittest.main()
