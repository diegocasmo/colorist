"""Compare the same source-defined picture regions across candidate grades."""

import csv
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from .color import qualify, scene
from .media import Movie, check_reference, require
from .proof import contact, proof_size, read_recipe
from .recipe import check_key, fields, numbers, processor, write_plan
from .survey import frame_cache, project, ranges, survey_size


def picture(path, size):
    w, h = size
    return np.memmap(path, "<u2", "r").reshape(-1, 3, h, w)


def candidate(movie, work, signature, raw, path, folder, frames, size):
    if path.suffix.lower() == ".json":
        recipe = read_recipe(path, signature, movie)
        plan = write_plan(recipe, frames, folder)
        result = folder / "candidate.gbr"
        with raw.open("rb") as src, result.open("wb") as out:
            subprocess.run([processor(work), *map(str, size), plan, "4"], stdin=src, stdout=out, check=True)
        return picture(result, size)
    rendered = Movie.open(path)
    check_reference(movie, rendered)
    cache, _ = project(rendered)
    return picture(meter_cache(rendered, cache, frames, size, sdr=True), size)


def meter_cache(movie, work, frames, size, *, sdr=False):
    if size != survey_size(movie):
        work = work / "detail"
        work.mkdir(exist_ok=True)
    return frame_cache(movie, work, frames, size, sdr=sdr)


def sample_area(pixels, rect):
    numbers(rect, 4)
    left, top, right, bottom = rect
    require(0 <= left < right <= 1 and 0 <= top < bottom <= 1, f"Invalid metering rectangle {rect}")
    h, w = pixels.shape[-2:]
    return pixels[..., round(top*h):round(bottom*h), round(left*w):round(right*w)]


def locations(probe, start, end, step):
    fields(probe, {"key", "rect"} if isinstance(probe, dict) and "rect" in probe
           else {"key", "points", "radius"})
    check_key(probe.get("key", {}))
    if "rect" in probe:
        return range(start, end, step)
    require(type(probe.get("radius")) is int and probe["radius"] >= 2, "Use a radius of at least 2 pixels")
    require(isinstance(probe.get("points"), list) and probe["points"], "Specify a rectangle or sample points")
    frames = []
    for point in probe["points"]:
        numbers(point, 3)
        require(all(type(n) is int for n in point), "A sample point needs an integer frame, x and y")
        frames.append(point[0])
    require(start <= frames[0] and frames[-1] < end and frames == sorted(set(frames)),
            "Sample frames must increase within the shot")
    return frames


def sample(signal, probe, indices):
    if "rect" in probe:
        return sample_area(signal, probe["rect"])[indices]
    # Only sample a moving feature where its position was checked. Interpolation
    # across a fast turn can replace the cheek with a shadow behind the ear.
    r = probe["radius"]
    h, w = signal.shape[-2:]
    result = []
    for i, (n, x, y) in zip(indices, probe["points"]):
        require(r <= x < w-r and r <= y < h-r, f"Sample extends outside the image at frame {n}")
        result.append(signal[i, :, y-r:y+r+1, x-r:x+r+1])
    return np.stack(result)


def overlay(signal, probe, index, mask):
    _, h, w = signal.shape
    mh, mw = mask.shape
    if "rect" in probe:
        x, y = round(probe["rect"][0]*w), round(probe["rect"][1]*h)
    else:
        _, cx, cy = probe["points"][index]
        x, y = cx - probe["radius"], cy - probe["radius"]
    span = max(mw, mh, round(w * .4)) + round(w * .12)
    left = max(0, min(w - span, x + (mw - span)//2))
    top = max(0, min(h - span, y + (mh - span)//2))
    crop = signal[[2, 0, 1], top:top+span, left:left+span].transpose(1, 2, 0)
    image = crop.astype(np.float32) / 65535
    area = image[y-top:y-top+mh, x-left:x-left+mw]
    area[mask] = .57 * area[mask] + np.array([0, .43, .34])
    border = (1, .76, .39)
    area[[0, -1], :] = border
    area[:, [0, -1]] = border
    return (image * 255 + .5).astype(np.uint8)


def mark_samples(folder, tiles, preview, name, probe, frames, indices, masks, active):
    if "points" in probe:
        chosen = range(len(frames))
    else:
        # Losing a subject is easiest to spot where the fewest pixels qualified.
        count = masks.sum(axis=(1, 2))
        chosen = sorted({0, len(frames)//2, len(frames)-1, int(count.argmin())})
    for i in chosen:
        marked = overlay(preview[indices[i]], probe, i, masks[i])
        h, w, _ = marked.shape
        path = folder / f"{len(tiles)}.ppm"
        path.write_bytes(f"P6\n{w} {h}\n255\n".encode() + marked.tobytes())
        status = f"{masks[i].sum()} px" if active[i] else "excluded"
        tiles.append((path, f"{name}  /  f{frames[i]}  /  {status}"))


def metering(data, probes, start, end, step, positions=None, preview=None):
    source = data["source"]
    reports, rows = {}, []
    for name, probe in probes.items():
        frames = locations(probe, start, end, step)
        indices = [positions[n] if positions else n for n in frames]
        region = sample(source, probe, indices)
        # A key derived from each graded image would measure a different population in every version.
        rgb = region[:, [2, 0, 1]].transpose(0, 2, 3, 1).astype(np.float32) / 65535
        stops, hue, chroma = scene(rgb)
        match = qualify(probe.get("key", {}), stops, hue, chroma) >= .5
        active = match.sum(axis=(1, 2)) >= 10
        require(active.any(), f"No lock on {name} starting at frame {start}")
        if preview is not None:
            mark_samples(*preview, name, probe, frames, indices, match, active)
        valid = match & active[:, None, None]
        reports[name] = {
            "frames": int(active.sum()), "sampled": len(active),
            "source_stops": round(float(np.median(stops[valid])), 2),
            "source_chroma": round(float(np.median(chroma[valid])), 3),
            "source_hue": round(float(np.angle(np.exp(1j * np.radians(hue[valid])).mean(), deg=True) % 360), 1),
        }
        for title, signal in data.items():
            if title == "source":
                continue
            area = sample(signal, probe, indices)
            r, g, b = area[:, [2, 0, 1]].astype(np.float32).transpose(1, 0, 2, 3) * (100 / 65535)
            level = .2126*r + .7152*g + .0722*b
            frame_levels = []
            for i in np.flatnonzero(active):
                frame_level = float(np.median(level[i][match[i]]))
                frame_levels.append(frame_level)
                rows.append([title, start, name, frames[i], int(match[i].sum()), round(frame_level, 3)])
            mid = np.median(frame_levels)
            reports[name][title] = {"Y": round(float(mid), 2),
                                    "Y10_Y90": np.percentile(frame_levels, [10, 90]).round(2).tolist(),
                                    "rgb": [round(float(np.median(channel[valid])), 2) for channel in (r, g, b)]}
    return reports, rows


def meter(movie, work, signature, regions, versions, step):
    probes = json.loads(regions.read_text())
    fields(probes, {"source_sha256", "width", "shots"})
    require(probes["source_sha256"] == signature, "These measurements belong to a different edit")
    for shot in probes["shots"]:
        fields(shot, {"start", "areas"})
        require(isinstance(shot["areas"], dict) and shot["areas"], "Specify areas for each shot")
    starts = [s["start"] for s in probes["shots"]]
    require(starts and all(type(n) is int for n in starts) and starts[0] == 0 and
            starts == sorted(set(starts)) and starts[-1] < movie.count,
            "Invalid measurement ranges")
    reserved = {"source", "frames", "sampled", "source_stops", "source_chroma", "source_hue"}
    require(step > 0 and len({p.stem for p in versions} - reserved) == len(versions),
            "Use a positive sample interval and unique version names")
    shots = list(zip(probes["shots"], ranges(starts, movie.count)))
    size = survey_size(movie)
    frames = list(range(movie.count))
    if "width" in probes:
        require(type(probes["width"]) is int and 0 < probes["width"] <= movie.size[0],
                "Specify a measurement width within the original frame")
        size = proof_size(movie, probes["width"])
        frames = sorted({n for shot, (start, end) in shots for area in shot["areas"].values()
                         for n in locations(area, start, end, step)})
    positions = {n: i for i, n in enumerate(frames)}
    raw = meter_cache(movie, work, frames, size)
    signals = {"source": picture(raw, size)}
    report = {}
    dest = work / ("meter-" + regions.stem)
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        for i, path in enumerate(versions):
            signals[path.stem] = candidate(movie, work, signature, raw, path, folder / str(i), frames, size)
        tiles = []
        preview = (folder, tiles, signals[versions[-1].stem])
        with (folder / "levels.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["version", "shot_start", "area", "frame", "pixels", "median_video_luma"])
            for shot, (start, end) in shots:
                report[start], rows = metering(signals, shot["areas"], start, end, step, positions, preview)
                writer.writerows(rows)
        sheets = contact([tiles[i:i+5] for i in range(0, len(tiles), 5)], dest / "samples.jpg", 230)
        (folder / "levels.csv").replace(dest / "levels.csv")
    (dest / "levels.json").write_text(json.dumps(report, indent=2) + "\n")
    return report, dest, sheets
