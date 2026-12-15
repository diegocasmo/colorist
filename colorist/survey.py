"""Find edit points and choose frames that challenge a proposed grade."""

import csv
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from .media import FFMPEG, digest, require, select


def project(movie):
    fingerprint = digest(movie.path)
    work = movie.path.parent / ".colorist" / f"{movie.path.stem}-{fingerprint[:12]}"
    work.mkdir(parents=True, exist_ok=True)
    return work, fingerprint


def frame_cache(movie, work, frames, size, *, sdr=False):
    require(frames and frames[0] >= 0 and frames[-1] < movie.count and frames == sorted(set(frames)),
            "Frame indices must be unique, ordered and within the movie")
    width, height = size
    whole = len(frames) == movie.count
    data = work / ("survey.gbr" if whole else "stills.gbr")
    record = data.with_suffix(".index")
    key = json.dumps([size, frames, sdr, str(movie.path), movie.path.stat().st_mtime_ns])
    expected = len(frames) * width * height * 6
    if record.exists() and record.read_text() == key and data.is_file() and data.stat().st_size == expected:
        return data
    matrix = "bt709" if sdr else "bt2020"
    resize = f"{width}:{height}:flags=area:" if size != movie.size else ""
    filters = ([] if whole else [select(frames)]) + [
        f"scale={resize}in_color_matrix={matrix}:in_range=tv:out_range=pc", "format=gbrp16le"]
    with tempfile.TemporaryDirectory(dir=work) as temp:
        stage = Path(temp) / "cache.gbr"
        subprocess.run([*FFMPEG, *movie.input(), "-vf", ",".join(filters),
                        "-fps_mode", "passthrough", "-f", "rawvideo", stage], check=True)
        require(stage.stat().st_size == expected, "Decoded frame count differs from the movie timeline")
        record.unlink(missing_ok=True)
        stage.replace(data)
        record.write_text(key)
    return data


def survey_size(movie):
    w, h = movie.size
    scale = min(1, 192 / max(w, h))
    return tuple(max(2, 2 * round(v * scale / 2)) for v in (w, h))


def analyze(movie, work):
    size = survey_size(movie)
    cache = frame_cache(movie, work, list(range(movie.count)), size)
    pixels = np.memmap(cache, "<u2", "r").reshape(movie.count, 3, -1)
    stats = np.zeros((movie.count, 6))
    previous = None
    for i, frame in enumerate(pixels):
        z = frame.astype(np.float32) / 65535
        g, b, r = z
        y = 0.2627 * r + 0.6780 * g + 0.0593 * b
        if previous is not None:
            diff = np.abs(z - previous)
            stats[i, :2] = diff.mean(), (diff.max(axis=0) > 0.075).mean()
        stats[i, 2:5] = np.percentile(y, [5, 50, 95])
        stats[i, 5] = y.mean()
        previous = z
    return stats


def boundaries(stats):
    change, coverage = stats[:, 0], stats[:, 1]
    peaks = []
    for n in range(1, len(change)):
        neighbors = np.r_[change[max(1, n-10):n], change[n+1:n+11]]
        floor = np.median(neighbors) if len(neighbors) else 0
        if change[n] >= max(0.036, 3.5 * floor) and coverage[n] >= 0.22:
            peaks.append(n)
    return [0, *peaks]


def ranges(starts, count):
    return zip(starts, starts[1:] + [count])


def samples(stats, start, end):
    # Include the cut pair, large moves and both exposure extremes, even in a short take.
    section = stats[start:end]
    motion = 1 + int(section[1:, 0].argmax()) if len(section) > 1 else 0
    return sorted({start, end - 1, start + motion, start + int(section[:, 5].argmin()),
                   start + int(section[:, 5].argmax()), *[start + int(f * len(section)) for f in (.2, .5, .8)]})


def survey(movie, work, fingerprint):
    stats = analyze(movie, work)
    starts = boundaries(stats)
    with (work / "timeline.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["frame", "seconds", "mean_rgb_change", "changed_fraction",
                         "hlg_y05", "hlg_y50", "hlg_y95", "hlg_mean"])
        for i, row in enumerate(stats):
            writer.writerow([i, f"{float(i / movie.rate):.6f}", *row.round(6)])
    shots, picks = [], []
    for start, end in ranges(starts, movie.count):
        shots.append({"start": start, "hero": (start + end) // 2, "note": "", "grade": {}, "windows": []})
        picks.extend(samples(stats, start, end))
    other = [int(i) for i in np.argsort(-stats[:, 0]) if i not in starts][:8]
    info = {"source_sha256": fingerprint, "rate": str(movie.rate), "frames": movie.count,
            "size": list(movie.size), "duration": str(movie.duration), "proposed_cuts": starts[1:],
            "other_changes": other, "inspection_frames": picks}
    (work / "survey.json").write_text(json.dumps(info, indent=2) + "\n")
    neutral = {"source_sha256": fingerprint, "title": "Neutral", "look": {}, "shots": shots}
    (work / "neutral.json").write_text(json.dumps(neutral, indent=2) + "\n")
    draft = work / "grade.json"
    if not draft.exists():
        draft.write_text(json.dumps({**neutral, "title": "First pass"}, indent=2) + "\n")
    return info
