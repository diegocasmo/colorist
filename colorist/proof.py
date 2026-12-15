"""Same-frame comparisons. All candidates go through the delivery pixel format."""

from hashlib import sha256
import json
from pathlib import Path
import random
import subprocess
import tempfile

from .color import GAMMA
from .media import FFMPEG, OUTPUT, check_reference, pipeline, raw_args, require
from .recipe import processor, validate, write_plan
from .survey import frame_cache


FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
PROFILE = "/System/Library/ColorSync/Profiles/sRGB Profile.icc"
PAPER = "#131516"
APPLE = 1.961


def display_filter(gamma):
    expr = (f"maxval*if(lte(pow(val/maxval,{gamma}),0.0031308),"
            f"12.92*pow(val/maxval,{gamma}),1.055*pow(val/maxval,{gamma}/2.4)-0.055)")
    return "lutrgb=" + ":".join(f"{c}='{expr}'" for c in "rgb")


def read_recipe(path, fingerprint, movie):
    recipe = json.loads(Path(path).read_text())
    validate(recipe, fingerprint, movie.count)
    return recipe


def proof_size(movie, width):
    require(width == 0 or (width >= 2 and width % 2 == 0), "Use an even proof width or 0 for native size")
    w, h = movie.size
    return (width, 2 * max(1, round(width * h / w / 2))) if 0 < width < w else movie.size


def stills(raw, size, frames, out, gamma, command=None):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp, raw.open("rb") as src:
        filters = []
        if command:
            filters += [OUTPUT, "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=gbrp16le"]
        filters += [display_filter(gamma), "format=rgb24"]
        writer = [*FFMPEG, *raw_args(*size, 1), "-i", "-", "-vf", ",".join(filters),
                  "-fps_mode", "passthrough", "-start_number", "0", "-color_trc", "iec61966-2-1",
                  "-color_primaries", "bt709", "-colorspace", "rgb", "-compression_level", "2",
                  Path(tmp) / "%06d.png"]
        pipeline(*([command] if command else []), writer, stdin=src)
        paths = []
        for i, frame in enumerate(frames):
            paths.append(out / f"{frame:06}.png")
            (Path(tmp) / f"{i:06}.png").replace(paths[-1])
        return paths


def contact(rows, path, width=270):
    """Each row consists of (image path, caption) pairs."""
    columns = max(map(len, rows))
    rows_per_page = min(6, max(1, 24 // columns))
    pages = []
    path.parent.mkdir(parents=True, exist_ok=True)
    for first in range(0, len(rows), rows_per_page):
        page = path if first == 0 else path.with_stem(f"{path.stem}-{len(pages) + 1}")
        args = ["magick", "montage", "-font", FONT, "-pointsize", str(max(12, width // 19)),
                "-fill", "#eceae5", "-background", PAPER]
        for row in rows[first:first + rows_per_page]:
            for file, label in row:
                args.extend(["(", file, "-thumbnail", f"{width}x", "-set", "label", label, ")"])
            args.extend(["null:"] * (columns - len(row)))
        subprocess.run([*args, "-tile", f"{columns}x", "-geometry", "+3+6", "-depth", "8",
                        "-profile", PROFILE, "-sampling-factor", "4:4:4", "-quality", "96", page], check=True)
        pages.append(page)
    return pages


def gallery(names, columns, frames, path, width):
    if len(columns) == 1:
        tiles = [(file, f"{names[0]}  /  {n:05}") for file, n in zip(columns[0], frames)]
        rows = [tiles[i:i+5] for i in range(0, len(tiles), 5)]
    else:
        rows = [[(file, f"{label}  /  {n:05}") for file, label in zip(files, names)]
                for n, files in zip(frames, zip(*columns))]
    return contact(rows, path, width)


def blind_columns(dest, names, columns):
    order = list(range(len(columns)))
    random.SystemRandom().shuffle(order)
    labels = [f"Option {i+1}" for i in range(len(columns))]
    key = {label: {"title": names[i], "folder": columns[i][0].parent.name}
           for label, i in zip(labels, order)}
    (dest / "key.json").write_text(json.dumps(key, indent=2) + "\n")
    return labels, [columns[i] for i in order]


def proof(movie, work, recipes, frames, *, width=540, gamma=GAMMA, baseline=None, label="proof",
          blind=False):
    require(not blind or len(recipes) + bool(baseline) >= 2, "Compare at least two versions for a blind proof")
    size = proof_size(movie, width)
    raw = frame_cache(movie, work, frames, size)
    # Keep a shuffled sheet and its answer key together across repeated trials.
    dest = Path(tempfile.mkdtemp(dir=work, prefix=f"blind-{label}-")) if blind else work / label
    names, columns = [], []
    if baseline:
        check_reference(movie, baseline)
        folder = dest / "reference"
        folder.mkdir(parents=True, exist_ok=True)
        ref = frame_cache(baseline, folder, frames, size, sdr=True)
        columns.append(stills(ref, size, frames, folder, gamma))
        names.append("Reference")
    for idx, recipe in enumerate(recipes):
        folder = dest / f"{idx + 1:02}"
        with tempfile.TemporaryDirectory(dir=work) as temp:
            plan = write_plan(recipe, frames, temp)
            command = [processor(work), *map(str, size), plan, "4"]
            columns.append(stills(raw, size, frames, folder, gamma, command))
        names.append(recipe["title"])
        (folder / "recipe.json").write_text(json.dumps(recipe, indent=2) + "\n")
    if blind:
        names, columns = blind_columns(dest, names, columns)
    return gallery(names, columns, frames, dest / "review.jpg", min(size[0], 360))


def apple(movie, work, frames, folder, width=540):
    source = Path(__file__).with_name("apple.m")
    binary = work / ("apple-" + sha256(source.read_bytes()).hexdigest()[:12])
    folder.mkdir(parents=True, exist_ok=True)
    if not binary.exists():
        subprocess.run(["clang", "-O2", "-fobjc-arc", "-Wno-deprecated-declarations",
                        "-framework", "Foundation", "-framework", "AVFoundation", "-framework", "ImageIO",
                        "-framework", "CoreGraphics", "-framework", "CoreMedia", source, "-o", binary], check=True)
    subprocess.run([binary, movie.path, folder, str(width), str(movie.rate.numerator),
                    str(movie.rate.denominator), *map(str, frames)], check=True)
    return [folder / f"{i:06}.png" for i in frames]
