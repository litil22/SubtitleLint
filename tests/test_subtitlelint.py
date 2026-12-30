import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from subtitlelint import audit, parse_srt, timestamp

CLI = Path(__file__).resolve().parents[1] / "subtitlelint.py"

def cue(n, start="00:00:00,000", end="00:00:02,000", text="नमस्ते दुनिया"):
    return f"{n}\n{start} --> {end}\n{text}"

class SubtitleTests(unittest.TestCase):
    def codes(self, text, **kwargs):
        return [f.code for f in audit(text, **kwargs)[1]]

    def test_valid_hindi_bom_crlf(self):
        content = "\ufeff" + cue(1).replace("\n", "\r\n")
        self.assertEqual(self.codes(content), [])
        self.assertEqual(parse_srt(content)[0][0].text, "नमस्ते दुनिया")

    def test_time(self):
        self.assertEqual(timestamp("01:02:03,456"), 3723456)
        for bad in ("00:60:00,000", "00:00:60,000", "1:00:01", "00:00:00.000"):
            with self.assertRaises(ValueError):
                timestamp(bad)

    def test_broken_index_and_time(self):
        self.assertIn("bad-index", self.codes("x\n00:00:00,000 --> 00:00:02,000\nhello"))
        self.assertIn("bad-timestamp", self.codes(cue(1,start="00:61:00,000")))
        self.assertIn("bad-timing", self.codes("1\nnot timing\nhello"))

    def test_overlap_and_order(self):
        s = cue(1,"00:00:05,000","00:00:07,000") + "\n\n" + cue(2,"00:00:04,000","00:00:06,000")
        self.assertIn("overlap", self.codes(s))
        self.assertIn("out-of-order", self.codes(s))

    def test_duplicate_and_nonseq(self):
        s = cue(1) + "\n\n" + cue(1,"00:00:02,000","00:00:04,000")
        self.assertIn("duplicate-index", self.codes(s))
        self.assertIn("nonsequential-index", self.codes(s))

    def test_end_equal_or_before(self):
        self.assertIn("nonpositive-duration", self.codes(cue(1,end="00:00:00,000")))

    def test_duration_and_reading(self):
        self.assertIn("short-duration", self.codes(cue(1,end="00:00:00,300",text="a long subtitle")))
        self.assertIn("fast-reading", self.codes(cue(1,end="00:00:00,300",text="a long subtitle")))
        self.assertIn("long-duration", self.codes(cue(1,end="00:00:10,000")))

    def test_lines(self):
        s = cue(1,text="123456\nhello\nworld")
        self.assertIn("long-line", self.codes(s,max_line=5))
        self.assertIn("too-many-lines", self.codes(s))

    def test_markup(self):
        self.assertNotIn("long-line", self.codes(cue(1,text="<i>okay</i>"),max_line=4))
        self.assertIn("empty-caption", self.codes(cue(1,text="<i></i>")))

    def test_empty_and_threshold(self):
        self.assertIn("empty-file", self.codes(""))
        with self.assertRaises(ValueError):
            audit(cue(1),max_cps=0)

    def test_cli_json_and_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"example.srt"
            p.write_text(cue(1,end="00:00:00,200"),encoding="utf-8")
            args=[sys.executable,str(CLI),str(p),"--format","json"]
            result=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,0)
            self.assertGreater(json.loads(result.stdout)["warnings"],0)
            result=subprocess.run(args+["--fail-on","warning"],capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            p.write_text("not subtitles",encoding="utf8")
            self.assertEqual(subprocess.run(args,capture_output=True).returncode,1)
            self.assertEqual(subprocess.run(args+["--fail-on","none"],capture_output=True).returncode,0)

if __name__=="__main__":
    unittest.main()
