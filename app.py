#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from flask import Flask, render_template, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"mp4", "mov", "mkv", "avi", "webm"}


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def ffprobe_resolution(video: Path) -> tuple[int, int]:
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
    w, h = out.split("x")
    return int(w), int(h)


def validate_region(region: Rect, width: int, height: int) -> None:
    if region.w <= 0 or region.h <= 0:
        raise ValueError("宽高必须大于 0")
    if region.x < 0 or region.y < 0:
        raise ValueError("x/y 必须大于等于 0")
    if region.x + region.w > width or region.y + region.h > height:
        raise ValueError("水印区域超出视频边界")


def build_filter(mode: str, region: Rect, width: int, height: int, blur_sigma: int) -> str:
    x, y, w, h = region.x, region.y, region.w, region.h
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
        right = width - (x + w)
        top = y
        bottom = height - (y + h)
        edge = min(left, right, top, bottom)
        if edge == bottom:
            return f"crop={width}:{height-h}:0:0,scale={width}:{height}"
        if edge == top:
            return f"crop={width}:{height-h}:0:{h},scale={width}:{height}"
        if edge == left:
            return f"crop={width-w}:{height}:{w}:0,scale={width}:{height}"
        return f"crop={width-w}:{height}:0:0,scale={width}:{height}"
    raise ValueError("不支持的模式")


app = Flask(__name__)


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    result_url = None

    if request.method == "POST":
        try:
            file = request.files.get("video")
            if file is None or file.filename == "":
                raise ValueError("请先上传视频")
            if not allowed_file(file.filename):
                raise ValueError("不支持的视频格式")

            mode = request.form.get("mode", "delogo")
            x = int(request.form.get("x", "0"))
            y = int(request.form.get("y", "0"))
            w = int(request.form.get("w", "0"))
            h = int(request.form.get("h", "0"))
            blur_sigma = int(request.form.get("blur_sigma", "20"))
            crf = int(request.form.get("crf", "20"))
            audio = request.form.get("audio", "copy")
            preview_seconds = int(request.form.get("preview_seconds", "0"))

            file_id = uuid.uuid4().hex
            filename = secure_filename(file.filename)
            src = UPLOAD_DIR / f"{file_id}_{filename}"
            output_name = f"{file_id}_clean.mp4"
            dst = OUTPUT_DIR / output_name
            file.save(src)

            width, height = ffprobe_resolution(src)
            rect = Rect(x=x, y=y, w=w, h=h)
            validate_region(rect, width, height)
            vf = build_filter(mode, rect, width, height, blur_sigma)

            cmd = [
                "ffmpeg", "-y", "-i", str(src), "-vf", vf,
                "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
            ]
            if preview_seconds > 0:
                cmd.extend(["-t", str(preview_seconds)])
            if audio == "aac":
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            else:
                cmd.extend(["-c:a", "copy"])
            cmd.append(str(dst))

            subprocess.run(cmd, check=True)
            result_url = url_for("download_file", filename=output_name)
        except Exception as exc:
            error = str(exc)

    return render_template("index.html", error=error, result_url=result_url)


@app.route('/download/<path:filename>')
def download_file(filename: str):
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
