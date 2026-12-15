"""Render once from the original. Promote the result only after decoding it again."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np

from .media import (DECODE, FFMPEG, OUTPUT, SDR_TAGS, digest, frame_expression, pipeline, raw_args,
                    require, select, verify)
from .recipe import processor, validate, write_plan
from .survey import ranges, survey_size


def evidence_frames(recipe, count):
    starts = [s["start"] for s in recipe["shots"]]
    ids = set()
    for shot, (start, end) in zip(recipe["shots"], ranges(starts, count)):
        ids.update([start, shot.get("hero", (start + end) // 2), end - 1])
    return sorted(ids)


def split_filter(frames, encoding, grid):
    width, height = grid
    prefix = f"{OUTPUT},split=3[picture]" if encoding else "showinfo=checksum=0,split=2"
    return (f"[0:v:0]{prefix}[check][sample];[check]scale={width}:{height}:flags=area,"
            f"format=gray16le[small];[sample]{select(frames)}[full]")


def taps(folder, name):
    return [arg for label in ("small", "full")
            for arg in ("-map", f"[{label}]", "-c:v", "rawvideo", "-fps_mode", "passthrough",
                        "-f", "rawvideo", folder / f"{name}-{label}.raw")]


def compare_encode(folder, movie, frames, grid):
    signals = []
    for name in ("before", "after"):
        small = folder / f"{name}-small.raw"
        full = folder / f"{name}-full.raw"
        require(small.stat().st_size == movie.count * grid[0] * grid[1] * 2, "Missing frames during comparison")
        require(full.stat().st_size == len(frames) * movie.size[0] * movie.size[1] * 3,
                "Incomplete quality samples")
        signals.append(np.memmap(small, "<u2", "r").reshape(movie.count, -1))
    diff = np.empty(movie.count)
    for i, (a, b) in enumerate(zip(*signals)):
        diff[i] = np.abs(a.astype(np.float32) - b).mean() / 65535
    args = raw_args(*movie.size, movie.rate, "yuv420p10le")
    subprocess.run([*FFMPEG, *args, "-i", "before-full.raw", *args, "-i", "after-full.raw",
                    "-lavfi", "ssim=stats_file=ssim.txt", "-f", "null", "-"], cwd=folder, check=True)
    data = (folder / "ssim.txt").read_text()
    scores = [float(x) for x in re.findall(r"All:([0-9.]+)", data)]
    require(len(scores) == len(frames), "SSIM did not score every inspection frame")
    return {"grid": list(grid), "max_frame_luma_mae": float(diff.max()), "worst_frame": int(diff.argmax()),
            "ssim_mean": float(np.mean(scores)), "ssim_by_frame": dict(zip(frames, scores))}


def encode(movie, recipe, work, folder, master):
    frames = evidence_frames(recipe, movie.count)
    grid = survey_size(movie)
    starts = [s["start"] for s in recipe["shots"]]
    plan = write_plan(recipe, range(movie.count), folder)
    decode = [*FFMPEG, *movie.input(), "-vf", DECODE, "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    grade = [processor(work), *map(str, movie.size), plan, "4"]
    # Test the actual pre-encoder YUV, including the final chroma downsample.
    encoder = [*FFMPEG, "-stats", "-stats_period", "10", *raw_args(*movie.size, movie.rate),
               "-i", "-", "-i", movie.path, "-filter_complex", split_filter(frames, True, grid),
               "-map", "[picture]", "-map", "1:a?", "-map_metadata", "-1", "-map_chapters", "-1",
               "-c:a", "copy", "-c:v", "libx265", "-preset", "medium", "-crf", "9", "-profile:v", "main10",
               "-tag:v", "hvc1", "-pix_fmt", "yuv420p10le", *SDR_TAGS,
               "-x265-params", "log-level=error:info=0:open-gop=0:keyint=96:aq-mode=3:aq-strength=0.94:"
               "qg-size=16:psy-rd=1.55:psy-rdoq=1.0:colorprim=bt709:transfer=bt709:colormatrix=bt709",
               "-forced-idr", "1", "-force_key_frames", "expr:" + frame_expression(starts),
               *movie.timing(), "-movflags", "+faststart", master, *taps(folder, "before")]
    pipeline(decode, grade, encoder)
    print("Verifying picture, timing and audio...", flush=True)
    after = ["-filter_complex", split_filter(frames, False, grid), *taps(folder, "after")]
    report = verify(movie, master, starts, evidence=after)
    report["encode"] = compare_encode(folder, movie, frames, grid)
    return report


def render(movie, recipe, work, output):
    output = Path(output).resolve()
    require(output.suffix.lower() == ".mov", "Use a .mov destination")
    settings = output.with_suffix(".grade.json")
    audit = output.with_suffix(".qc.json")
    require(not any(f.exists() for f in (output, settings, audit)), "Choose a new output name")
    validate(recipe, digest(movie.path), movie.count)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        master = folder / "master.mov"
        report = encode(movie, recipe, work, folder, master)
        require(digest(movie.path) == recipe["source_sha256"], "Source changed during render")
        report["source_sha256"] = recipe["source_sha256"]
        (folder / "settings").write_text(json.dumps(recipe, indent=2) + "\n")
        (folder / "audit").write_text(json.dumps(report, indent=2) + "\n")
        for src, dest in ((folder / "settings", settings), (folder / "audit", audit), (master, output)):
            os.link(src, dest)
    return report
