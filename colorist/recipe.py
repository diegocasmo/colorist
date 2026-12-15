"""A film has one shared look and an explicit trim for every shot."""

from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np

from .color import GAMMA, STOPS, cube
from .media import require


FULL = [-2, -1, 2, 3]
KEY = {"hue", "stops", "chroma"}
GRADE = {"tone", "exposure", "balance", "saturation", "shadows", "lights", "key", "bands"}
TABLE_SIZE = 129


def fields(data, allowed):
    require(isinstance(data, dict), "Expected a settings object")
    require(not (extra := set(data) - allowed), f"Unknown settings {sorted(extra)}")


def numbers(values, count):
    require(isinstance(values, list) and len(values) == count and
            all(type(x) in (int, float) and np.isfinite(x) for x in values),
            f"Expected {count} finite numbers, received {values}")


def channels(data, channels):
    for name, size in channels.items():
        if name in data:
            numbers(data[name], size)


def band_range(values):
    numbers(values, 4)
    a, b, c, d = values
    require(a < b <= c < d, f"Invalid feathered range {values}")


def adjustments(data):
    for field in ("exposure", "saturation", "rotate", "core"):
        if field in data:
            numbers([data[field]], 1)
    require(data.get("saturation", 1) >= 0, "Negative saturation")


def check_key(key, *, band=False):
    fields(key, KEY | ({"saturation", "exposure", "rotate", "toward"} if band else set()))
    adjustments(key)
    channels(key, {"hue": 3, "toward": 2})
    if "hue" in key:
        _, inner, outer = key["hue"]
        require(0 <= inner < outer <= 180, "Hue widths must increase within 0 to 180 degrees")
    if "toward" in key:
        require("hue" in key and 0 <= key["toward"][1] <= 1, "Invalid target hue mix")
    for name in ("chroma", "stops"):
        if name in key:
            band_range(key[name])


def check_grade(grade):
    fields(grade, GRADE)
    adjustments(grade)
    channels(grade, {"balance": 3, "lights": 2, "shadows": 2, "tone": len(STOPS)})
    if "tone" in grade:
        values = grade["tone"]
        require(0 <= values[0] < values[-1] <= 1 and np.all(np.diff(values) > 0),
                "Tone values must increase across the stops and stay in [0, 1]")
    check_key(grade.get("key", {}))
    require(isinstance(grade.get("bands", []), list), "Expected a list of color bands")
    for band in grade.get("bands", []):
        check_key(band, band=True)


def check_window(w, start, end, has_key):
    fields(w, {"ellipse", "gradient", "track", "outside", "core", "exposure", "tint",
               "saturation", "level", "color", "keyed"})
    require(("ellipse" in w) != ("gradient" in w), "Choose one window shape")
    adjustments(w)
    channels(w, {"ellipse": 4, "gradient": 4, "tint": 3})
    for name in ("keyed", "outside"):
        require(type(w.get(name, False)) is bool, f"{name} must be true or false")
    require(not w.get("keyed") or has_key, "A keyed window needs a key")
    for name in ("level", "color"):
        if name in w:
            band_range(w[name])
    if "ellipse" in w:
        require(min(w["ellipse"][2:]) > 0 and 0 <= w.get("core", 0) < 1, "Invalid ellipse")
        if "track" in w:
            require(bool(w["track"]), "Empty track")
            previous = start - 1
            for point in w["track"]:
                numbers(point, 3)
                require(type(point[0]) is int and previous < point[0] < end,
                        "Track frames must increase and stay inside the shot")
                previous = point[0]
    else:
        require(not ({"track", "core", "outside"} & set(w)), "Only ellipses can have a track or core")
        require(w["gradient"][:2] != w["gradient"][2:], "Gradient has zero length")


def validate(recipe, source_hash, count):
    fields(recipe, {"source_sha256", "title", "look", "shots"})
    require(recipe.get("source_sha256") == source_hash, "This recipe belongs to a different edit")
    require(isinstance(recipe.get("title"), str) and recipe["title"].strip(), "Missing grade title")
    check_grade(recipe["look"])
    shots = recipe["shots"]
    require(isinstance(shots, list) and all(isinstance(s, dict) for s in shots), "Expected a shot list")
    starts = [shot["start"] for shot in shots]
    require(starts and starts[0] == 0 and all(type(i) is int and 0 <= i < count for i in starts)
            and starts == sorted(set(starts)), "Shots must start at 0 and increase within the movie")
    for shot, end in zip(shots, starts[1:] + [count]):
        fields(shot, {"start", "note", "hero", "grade", "windows"})
        require(isinstance(shot.get("note", ""), str), "Expected a text note")
        require(isinstance(shot.get("windows", []), list), "Expected a list of windows")
        if "hero" in shot:
            require(type(shot["hero"]) is int and shot["start"] <= shot["hero"] < end,
                    "Hero frame is outside its shot")
        check_grade(shot.get("grade", {}))
        key = shot.get("grade", {}).get("key", recipe["look"].get("key"))
        for w in shot.get("windows", []):
            check_window(w, shot["start"], end, bool(key))
    return starts


def trim(look, changes):
    return {**look, **changes, "bands": [*look.get("bands", []), *changes.get("bands", [])]}


def window_values(w, frame):
    if "ellipse" in w:
        x, y, u, v = w["ellipse"]
        if "track" in w:
            t, cx, cy = np.asarray(w["track"]).T
            x, y = np.interp(frame, t, cx), np.interp(frame, t, cy)
        shape = [1, x, y, u, v, w.get("core", 0.2) ** 2, int(w.get("outside", False))]
    else:
        x, y, ex, ey = w["gradient"]
        shape = [0, x, y, ex - x, ey - y, 0, 1]
    return [*shape, int(w.get("keyed", False)), int("color" in w),
            2 ** (w.get("exposure", 0) / GAMMA) - 1, w.get("saturation", 1) - 1,
            *w.get("tint", [0, 0, 0]), *w.get("level", FULL), *w.get("color", FULL)]


def write_plan(recipe, frames, folder, size=TABLE_SIZE):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    shots = recipe["shots"]
    starts = [s["start"] for s in shots]
    tables, by_shot = {}, {}
    plan = folder / "frames.txt"
    with plan.open("w") as out:
        print(size, len(frames), file=out)
        for frame in frames:
            index = bisect_right(starts, frame) - 1
            shot = shots[index]
            if index not in by_shot:
                grade = trim(recipe["look"], shot.get("grade", {}))
                key = json.dumps(grade, sort_keys=True)
                if key not in tables:
                    table = cube(grade, size)
                    table.tofile(folder / f"{index}.table")
                    tables[key] = index
                by_shot[index] = tables[key]
            windows = shot.get("windows", [])
            print(by_shot[index], len(windows), file=out)
            for w in windows:
                print(*window_values(w, frame), file=out)
    return plan


def processor(folder):
    source = Path(__file__).with_name("process.cpp")
    binary = folder / ("process-" + sha256(source.read_bytes()).hexdigest()[:12])
    if not binary.exists():
        subprocess.run(["clang++", "-std=c++17", "-O3", "-ffp-contract=fast", "-mcpu=native",
                        "-pthread", source, "-o", binary], check=True)
    return binary
