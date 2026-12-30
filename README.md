# SubtitleLint
A dependency-free, offline SRT quality checker for editors, translators and developers. It catches structural, timing and readability problems before delivering subtitles to a client. It **never rewrites** your input file.

## Use
Python 3.11+. Clone this repository and run:
```sh
python subtitlelint.py examples/demo.srt
python subtitlelint.py examples/demo.srt --format json --fail-on none
python subtitlelint.py captions.srt --max-cps 18 --max-line 38 --fail-on warning
```
Install locally if desired: `python -m pip install .` then `subtitlelint captions.srt`.

Checks include malformed cue numbers or timestamps, duplicates and out-of-order cues, overlapping captions, empty text, duration, number of lines, line length, and reading speed. The demo contains a deliberate overlap.

Default thresholds (configurable): 20 Unicode code points per second, 42 per line, 2 lines, 500–7000 ms per cue. These are heuristics, not a universal subtitle standard. Hindi combining marks count as code points, not visual characters; adjust thresholds for your language and audience. Simple HTML-like tags are excluded from counts. Supports UTF-8 SRT with optional BOM and CRLF; does not support WebVTT or validate audio synchronization.

JSON has a schema version, cue count, warning/error counts, and machine-readable findings. Exit codes: 0 success/no selected threshold violations; 1 violations at selected threshold; 2 invalid input. Default `--fail-on error`; choose `warning` to treat warnings as failures, or `none` for reporting only.
No network access is required and text stays on your machine.

## Development
```sh
python -m unittest discover -s tests -v
```
The example is fictional and the code is MIT licensed. Contributions and reproducible bug reports are welcome.
