#!/usr/bin/env python3
"""Video watermark removal utility based on ffmpeg.

Improvements over a minimal wrapper:
- Strict input validation (region bounds, positive sizes, file checks).
- Optional preview mode to verify filter behavior quickly.
- Optional re-encode audio to avoid container/audio-copy incompatibilities.
- Better failure messages when ffmpeg/ffprobe are unavailable.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class Resolution:
    width: int
    height: int


def run(cmd: list[str]) -> None:
    print("Running:", " ".join(shlex.quote(x) for x in cmd))
    subprocess.run(cmd, check=True)


def ensure_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise RuntimeError(f"Required binary not found in PATH: {name}")


def ffprobe_resolution(video: Path) -> Resolution:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-of",
        "csv=s=x:p=0",
        str(video),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    width_str, height_str = out.split("x")
    return Resolution(width=int(width_str), height=int(height_str))


def validate_region(region: Rect, res: Resolution) -> None:
    if region.w <= 0 or region.h <= 0:
        raise ValueError("--w and --h must be positive")
    if region.x < 0 or region.y < 0:
        raise ValueError("--x and --y must be non-negative")
    if region.x + region.w > res.width or region.y + region.h > res.height:
        raise ValueError(
            f"Watermark region ({region.x},{region.y},{region.w},{region.h}) exceeds video bounds {res.width}x{res.height}"
        )


def build_filter(mode: str, region: Rect, res: Resolution, blur_sigma: int) -> str:
    x, y, w, h = region.x, region.y, region.w, region.h
    iw, ih = res.width, res.height

    if mode == "delogo":
        return f"delogo=x={x}:y={y}:w={w}:h={h}:show=0"

    if mode == "blur":
        return (
            "[0:v]split=2[base][mask];"
            f"[mask]crop={w}:{h}:{x}:{y},gblur=sigma={blur_sigma}[blurred];"
            f"[base][blurred]overlay={x}:{y}"
        )

    if mode == "crop":
        left = x
        right = iw - (x + w)
        top = y
        bottom = ih - (y + h)
        edge = min(left, right, top, bottom)

        if edge == bottom:
            return f"crop={iw}:{ih-h}:0:0,scale={iw}:{ih}"
        if edge == top:
            return f"crop={iw}:{ih-h}:0:{h},scale={iw}:{ih}"
        if edge == left:
            return f"crop={iw-w}:{ih}:{w}:0,scale={iw}:{ih}"
        return f"crop={iw-w}:{ih}:0:0,scale={iw}:{ih}"

    raise ValueError(f"Unsupported mode: {mode}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Video watermark removal tool")
    parser.add_argument("input", type=Path, help="Input video path")
    parser.add_argument("output", type=Path, help="Output video path")
    parser.add_argument("--mode", choices=["delogo", "blur", "crop"], default="delogo")
    parser.add_argument("--x", type=int, required=True, help="Watermark x")
    parser.add_argument("--y", type=int, required=True, help="Watermark y")
    parser.add_argument("--w", type=int, required=True, help="Watermark width")
    parser.add_argument("--h", type=int, required=True, help="Watermark height")
    parser.add_argument("--blur-sigma", type=int, default=20, help="Blur sigma for blur mode")
    parser.add_argument("--crf", type=int, default=20, help="x264 CRF (smaller = better quality)")
    parser.add_argument("--audio", choices=["copy", "aac"], default="copy", help="Audio strategy")
    parser.add_argument("--preview-seconds", type=int, default=0, help="Only export first N seconds for quick preview")
    args = parser.parse_args()

    if not args.input.exists() or not args.input.is_file():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1

    try:
        ensure_binary("ffprobe")
        ensure_binary("ffmpeg")
        res = ffprobe_resolution(args.input)
        region = Rect(args.x, args.y, args.w, args.h)
        validate_region(region, res)
        vf = build_filter(args.mode, region, res, args.blur_sigma)
    except (RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(args.input),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-crf",
        str(args.crf),
        "-preset",
        "medium",
    ]

    if args.preview_seconds > 0:
        cmd.extend(["-t", str(args.preview_seconds)])

    if args.audio == "copy":
        cmd.extend(["-c:a", "copy"])
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])

    cmd.append(str(args.output))

    try:
        run(cmd)
    except subprocess.CalledProcessError as exc:
        print(f"ffmpeg failed with code {exc.returncode}", file=sys.stderr)
        return exc.returncode or 1

    print(f"Done: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
