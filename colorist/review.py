"""Check the delivered file through Apple's decoder and a local HD transcode."""

import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .media import FFMPEG, SDR_TAGS, Movie, check_reference, frame_expression, require, verify
from .proof import APPLE, FONT, PAPER, apple, contact, proof_size, stills
from .recipe import processor, write_plan
from .survey import analyze, frame_cache, project, ranges


def stress(movie, work):
    output = work / "hd-preview.mp4"
    if output.exists():
        return Movie.open(output)
    scale = "1080:-2" if movie.size[0] < movie.size[1] else "-2:1080"
    with tempfile.TemporaryDirectory(dir=work) as temp:
        staged = Path(temp) / output.name
        # Rounding the long side to an even size can give the preview non-square pixels.
        subprocess.run([*FFMPEG, *movie.input(), "-vf", f"scale={scale}:flags=lanczos,setsar=1,format=yuv420p",
                        "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-maxrate", "6M",
                        "-bufsize", "12M", *SDR_TAGS, "-fps_mode", "passthrough", staged], check=True)
        staged.replace(output)
    return Movie.open(output)


def images(movie, frames, width):
    work, _ = project(movie)
    hd = stress(movie, work)
    require(hd.count == movie.count and hd.rate == movie.rate, "HD test lost sync")
    size = proof_size(hd, width)
    subset = frame_cache(hd, work, frames, size, sdr=True)
    return {"hd": stills(subset, size, frames, work / "hd", 2.2),
            "apple": apple(movie, work, frames, work / "apple", width)}


def embedded(path):
    data = subprocess.check_output(["magick", path, "-alpha", "off", "-sampling-factor", "4:4:4",
                                    "-quality", "96", "jpg:-"])
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def inspection_rows(stats, recipe, worst):
    sections = []
    starts = [s["start"] for s in recipe["shots"]]
    for start, end in ranges(starts, len(stats)):
        if start:
            sections.append(("Cut", range(max(0, start-2), min(len(stats), start+3))))
        moving = start + 1 + int(stats[start+1:end, 0].argmax()) if end > start + 1 else start
        sections.append(("Motion", range(max(start, moving-2), min(end, moving+3))))
    sections.append(("Encode", range(max(0, worst-2), min(len(stats), worst+3))))
    return sections


def inspect(source, work, recipe, master, cache):
    quality = json.loads(master.path.with_suffix(".qc.json").read_text())
    rows = inspection_rows(analyze(source, work), recipe, quality["encode"]["worst_frame"])
    frames = sorted({n for _, group in rows for n in group})
    pages = []
    for movie, name in [(master, "master"), (stress(master, cache), "hd")]:
        folder = cache / f"inspection-{name}"
        folder.mkdir(exist_ok=True)
        size = proof_size(movie, 540)
        raw = frame_cache(movie, folder, frames, size, sdr=True)
        images = dict(zip(frames, stills(raw, size, frames, folder, 2.2)))
        tiles = [[(images[n], f"{name.upper()}   /   {kind}   /   {n:05}") for n in group]
                 for kind, group in rows]
        pages.extend(contact(tiles, folder / "review.jpg"))
    return pages


def review(source, work, recipe, master, baseline=None):
    for m in [master, *([baseline] if baseline else [])]:
        check_reference(source, m)
    frames = [s.get("hero", s["start"]) for s in recipe["shots"]]
    width = min(810, source.size[0])
    cache, _ = project(master)
    neutral = {"shots": [{"start": 0}], "look": {}}
    output = master.path.with_name(master.path.stem + "_compare.jpg")
    deck = {"title": recipe["title"], "size": list(source.size), "takes": [], "baseline": bool(baseline)}
    for s, f in zip(recipe["shots"], frames):
        deck["takes"].append({"frame": f, "seconds": float(f/source.rate), "note": s.get("note", "")})
    versions = {}
    with tempfile.TemporaryDirectory(dir=work) as temp:
        raw = frame_cache(source, work, frames, source.size)
        plan = write_plan(neutral, frames, temp)
        cmd = [processor(work), *map(str, source.size), plan, "4"]
        versions["Neutral"] = {}
        for mode, gamma in (("apple", APPLE), ("hd", 2.2)):
            folder = cache / f"neutral-{mode}"
            full = stills(raw, source.size, frames, folder, gamma, cmd)
            for file in full:
                subprocess.run(["magick", file, "-resize", f"{width}x", file], check=True)
            versions["Neutral"][mode] = full
    if baseline:
        versions["Previous"] = images(baseline, frames, width)
    versions["Final"] = images(master, frames, width)
    rows = []
    for i, take in enumerate(deck["takes"]):
        row = []
        for name, media in versions.items():
            row.append((media["apple"][i], f"{i+1:02}   /   {name}   /   f{frames[i]}"))
            take[name] = {mode: embedded(paths[i]) for mode, paths in media.items()}
        rows.append(row)
    sheets = contact(rows, output, width)
    view = output.with_suffix(".html")
    template = Path(__file__).with_name("comparison.html").read_text()
    payload = json.dumps(deck, separators=(",", ":")).replace("<", "\\u003c")
    view.write_text(template.replace("__DECK__", payload))
    return [view, *sheets, *inspect(source, work, recipe, master, cache)]


def motion(source, recipe, master, baseline):
    check_reference(source, master)
    check_reference(source, baseline)
    output = master.path.with_name(master.path.stem + "_compare.mov")
    require(not output.exists(), "A motion comparison already exists")
    width, height = proof_size(source, 1080)
    header = max(24, 2 * round(width / 30))
    starts = [s["start"] for s in recipe["shots"]]
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        staged = folder / "pair.mov"
        title = folder / "title.png"
        subprocess.run(["magick", "-size", f"{width}x{header}", "-font", FONT, "-gravity", "center",
                        "-pointsize", str(header * 2 // 5), "-background", PAPER, "-fill", "#efefed",
                        "label:Previous", "-fill", "#efc48b", "label:Final", "+append", f"PNG24:{title}"],
                       check=True)
        scale = f"scale={width}:{height}:flags=lanczos,format=yuv420p10le"
        # Keep each panel at the same scale. Labels live outside the photographs.
        graph = (f"[0:{baseline.video['index']}]{scale}[left];[1:{master.video['index']}]{scale}[right];"
                 "[left][right]hstack[pair];[2:v]scale=out_color_matrix=bt709:out_range=tv,"
                 "format=yuv420p10le[labels];[labels][pair]vstack,setsar=1[view]")
        subprocess.run([*FFMPEG, "-threads", "4", "-i", baseline.path, "-threads", "4", "-i", master.path,
                        "-framerate", str(source.rate), "-i", title, "-filter_complex", graph,
                        "-map", "[view]", "-map", "1:a?", "-map_metadata", "-1", "-map_chapters", "-1",
                        "-c:a", "copy", "-c:v", "libx265", "-preset", "fast", "-crf", "14",
                        "-pix_fmt", "yuv420p10le", "-profile:v", "main10", "-tag:v", "hvc1", *SDR_TAGS,
                        "-x265-params", "log-level=error:info=0:open-gop=0:keyint=96:colorprim=bt709:"
                        "transfer=bt709:colormatrix=bt709", "-forced-idr", "1", "-force_key_frames",
                        "expr:" + frame_expression(starts), *source.timing(), "-movflags", "+faststart",
                        "-stats", "-stats_period", "10", staged], check=True)
        verify(source, staged, starts, expected_size=(width * 2, height + header))
        os.link(staged, output)
    return output
