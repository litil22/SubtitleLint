#!/usr/bin/env python3
"""Offline SRT timing and readability audit (no subtitle edits)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "0.1.0"
TIME_RE = re.compile(r"^(\d{2,}):(\d{2}):(\d{2}),(\d{3})$")
TIMING_RE = re.compile(r"^(\S+)\s*-->\s*(\S+)\s*$")
TAG_RE = re.compile(r"<[^>]+>")

@dataclass(frozen=True)
class Cue:
    index: int
    start_ms: int
    end_ms: int
    text: str

@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    cue: int | None
    message: str


def timestamp(value: str) -> int:
    match = TIME_RE.fullmatch(value)
    if not match:
        raise ValueError("expected HH:MM:SS,mmm")
    hours, minutes, seconds, millis = map(int, match.groups())
    if minutes >= 60 or seconds >= 60:
        raise ValueError("minutes and seconds must be under 60")
    return ((hours*60 + minutes)*60 + seconds)*1000 + millis


def parse_srt(text: str) -> tuple[list[Cue], list[Finding]]:
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n[ \t]*\n+", text.strip()) if text.strip() else []
    cues, findings = [], []
    seen = set()
    for block_no, block in enumerate(blocks, 1):
        lines = block.split("\n")
        try:
            index = int(lines[0].strip())
            if index < 1:
                raise ValueError
        except (ValueError, IndexError):
            findings.append(Finding("bad-index", "error", None, f"Block {block_no}: expected positive cue number"))
            continue
        if index in seen:
            findings.append(Finding("duplicate-index", "error", index, "Cue number appears more than once"))
        if index != block_no:
            findings.append(Finding("nonsequential-index", "warning", index, f"Expected cue number {block_no}"))
        seen.add(index)
        m = TIMING_RE.fullmatch(lines[1].strip()) if len(lines) > 1 else None
        if not m:
            findings.append(Finding("bad-timing", "error", index, "Missing or malformed timing line"))
            continue
        try:
            start, end = map(timestamp, m.groups())
        except ValueError as exc:
            findings.append(Finding("bad-timestamp", "error", index, str(exc)))
            continue
        caption = "\n".join(lines[2:]).strip()
        cues.append(Cue(index, start, end, caption))
    if not blocks:
        findings.append(Finding("empty-file", "error", None, "No subtitle blocks found"))
    return cues, findings


def visible(line: str) -> str:
    return TAG_RE.sub("", line).strip()


def audit(text: str, max_cps: float = 20, max_line: int = 42,
          min_ms: int = 500, max_ms: int = 7000, max_lines: int = 2) -> tuple[list[Cue], list[Finding]]:
    if max_cps <= 0 or max_line <= 0 or min_ms < 0 or max_ms < min_ms or max_lines <= 0:
        raise ValueError("thresholds must be positive and max duration must be >= minimum")
    cues, out = parse_srt(text)
    previous_start = -1
    furthest_end = -1
    for cue in cues:
        idx, duration = cue.index, cue.end_ms - cue.start_ms
        def add(code: str, severity: str, msg: str) -> None:
            out.append(Finding(code, severity, idx, msg))
        if cue.start_ms < previous_start:
            add("out-of-order", "error", "Start time precedes previous cue")
        if cue.start_ms < furthest_end:
            add("overlap", "error", f"Starts {furthest_end-cue.start_ms} ms before a preceding cue ends")
        previous_start = cue.start_ms
        furthest_end = max(furthest_end, cue.end_ms)
        if duration <= 0:
            add("nonpositive-duration", "error", "Cue must end after it starts")
        elif duration < min_ms:
            add("short-duration", "warning", f"{duration} ms is below {min_ms} ms")
        elif duration > max_ms:
            add("long-duration", "warning", f"{duration} ms exceeds {max_ms} ms")
        lines = [visible(line) for line in cue.text.splitlines()]
        nonblank = [line for line in lines if line]
        if not nonblank:
            add("empty-caption", "error", "No visible subtitle text")
        if len(nonblank) > max_lines:
            add("too-many-lines", "warning", f"{len(nonblank)} lines exceeds {max_lines}")
        for n, line in enumerate(lines, 1):
            if len(line) > max_line:
                add("long-line", "warning", f"Line {n}: {len(line)} code points exceeds {max_line}")
        chars = sum(len(s) for s in nonblank)
        if duration > 0 and chars*1000/duration > max_cps:
            add("fast-reading", "warning", f"{chars*1000/duration:.1f} code points/s exceeds {max_cps:g}")
    return cues, out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, help="UTF-8 .srt file")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.add_argument("--max-cps", type=float, default=20)
    p.add_argument("--max-line", type=int, default=42)
    p.add_argument("--min-ms", type=int, default=500)
    p.add_argument("--max-ms", type=int, default=7000)
    p.add_argument("--max-lines", type=int, default=2)
    p.add_argument("--fail-on", choices=("none", "error", "warning"), default="error")
    p.add_argument("--version", action="version", version=VERSION)
    a = p.parse_args(argv)
    try:
        # Refuse non-finite rate values: NaN otherwise disables warnings.
        import math
        if not math.isfinite(a.max_cps):
            raise ValueError("max-cps must be finite")
        cues, findings = audit(a.file.read_text(encoding="utf-8-sig"), a.max_cps, a.max_line,
                               a.min_ms, a.max_ms, a.max_lines)
    except (OSError, UnicodeError, ValueError) as e:
        p.error(str(e))
    errors = sum(f.severity == "error" for f in findings)
    warnings = len(findings) - errors
    if a.format == "json":
        print(json.dumps({"schema_version": 1, "tool_version": VERSION, "cue_count": len(cues),
                          "errors": errors, "warnings": warnings,
                          "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        print(f"SubtitleLint: {len(cues)} parsed cues; {errors} errors, {warnings} warnings")
        for f in findings:
            loc = f"cue {f.cue}" if f.cue is not None else "file"
            print(f"[{f.severity.upper()}] {loc} {f.code}: {f.message}")
    return int((a.fail_on == "error" and errors > 0) or (a.fail_on == "warning" and bool(findings)))


if __name__ == "__main__":
    sys.exit(main())
