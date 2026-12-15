# Building a grade

Run `uv run python -m colorist --help` from the repo root for the available commands. The [grade skill](.agents/skills/grade/SKILL.md) describes when to use them.

## Setup

On an Apple Silicon Mac with [Homebrew](https://brew.sh), [mise](https://mise.jdx.dev) and Apple's command line tools, run `./setup.sh`. Run the tests with `uv run python -m unittest discover -v`.

For sandboxed runs after setup, `uv run --no-cache --offline --frozen python` uses the installed environment without writing the shared cache. The Apple decode needs permission to use native media services.

## Delivery

- Input is a finished, upright, square-pixel, constant-rate, 10-bit HLG BT.2020 edit in video range, with one picture track starting at zero. Dolby Vision 8.4 footage uses its HLG base layer. The engine rejects unrecognized transfers and variable frame timing.
- The master is a Rec.709 SDR Main 10 HEVC MOV at the original size, rate and presentation times. The audio streams are copied. The renderer checks the compressed or PCM payload, decoded samples, format and timing before publishing the file locally.
- The master sits beside its `.grade.json` settings, `.qc.json` report, comparison sheets and an offline HTML viewer. A revision can include a synchronized `_compare.mov` with the previous grade on the left. The HD viewing test is a local H.264 simulation. The Mac check uses AVFoundation and ColorSync on the encoded movie.
- Working files live in `.colorist/<source>-<hash>/` beside the input. Keep the recipe and reports with the delivery. The source and existing masters stay intact.

## Shot list

`study` creates a neutral recipe and a working `grade.json` for the input. Repeating the scan preserves the working file. Start new trials from copies of `neutral.json` and correct the proposed cuts against the footage.

`source_sha256` binds settings to the source. `title` names the trial in the proof. `look` sets the common treatment. Each entry in `shots` has an inclusive `start` frame, beginning with zero. The next start ends the previous shot. Set `hero` to a frame in that range for the viewer and `note` to a short visual observation.

A shot's `grade` replaces corresponding fields in `look`. Only `bands` append. A shot can have an empty grade. Use `windows` for local corrections.

## Tone and color

Decode the video-range BT.2020 matrix to RGB, invert the [HLG curve in BT.2100, Table 5](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.2100-3-202502-I%21%21PDF-E.pdf#page=8), then balance the linear channels. The transform uses [Oklab](https://bottosson.github.io/posts/oklab/) for lightness, hue and relative chroma. It retains colors outside the delivery primaries through the creative adjustments. The final chroma roll-off starts at 80% of the available radius for that lightness and hue.

This is a creative SDR rendering of the HLG base layer. The tone curve sets display code values directly. Exposure coordinates are `log2(L³ / 0.05)` for balanced Oklab lightness L. These are relative working coordinates in the edited image. They do not recover camera stops or absolute display brightness.

| Setting | Units and effect |
| --- | --- |
| `balance` | Three linear RGB gains expressed in stops. Zero is neutral. |
| `exposure` | Offset in stops before the curve. |
| `tone` | Fourteen strictly increasing output levels in [0, 1]. Knots are at -12, -8, -6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 4 and 6. The spline holds the endpoints. |
| `saturation` | Relative chroma multiplier. One keeps the current strength. |
| `shadows`, `lights` | Oklab a and b offsets in the dark or light part of the curve. Small values matter. |
| `key` | One optional source selection for windows marked `keyed`. |
| `bands` | List of color selections and changes. All read the same balanced input. Exposure and hue shifts add, saturation multiplies. |

A selection can combine `hue` in degrees as `[center, inner half-width, outer half-width]`, `chroma` as C/L and `stops`. Four-value ranges use `[fade in, full, full, fade out]`. Omit a range to include everything on that axis. Hue selection fades away on near-neutral and very dark pixels. A band may change `exposure`, `saturation`, `rotate` in degrees or `toward` as `[target hue, fraction]`. For example, this band softens a bright yellow reflection.

```json
{
  "hue": [84, 11, 30],
  "chroma": [0.09, 0.193, 0.79, 1.1],
  "saturation": 0.83,
  "toward": [64, 0.276],
  "exposure": -0.175
}
```

## Local adjustments

Coordinates are fractions of image width and height from the top left. An `ellipse` uses `[cx, cy, radius x, radius y]`. Its `core` is a fraction of each radius, default 0.2. The feather follows squared radius to the edge. `outside` inverts it. A `track` is a list of `[absolute frame, cx, cy]` points. It replaces the center, interpolates linearly and holds the end positions. A `gradient` fades from zero to full strength along `[x0, y0, x1, y1]`.

All windows sample the same image before local adjustments. `level` selects encoded Rec.709 luma and `color` selects the difference between the largest and smallest RGB channel. Both accept the four-value ranges above. `keyed: true` also intersects the source key. Use `exposure` to change levels above the black floor, `saturation` to scale color relative to luma and `tint` to add three encoded RGB offsets.

```json
{
  "ellipse": [0.25, 0.31, 0.24, 0.19],
  "track": [[1268, 0.25, 0.31], [1560, 0.215, 0.26]],
  "core": 0.36,
  "keyed": true,
  "exposure": 0.12
}
```

## Measurements

Build the measurement file from the current edit. Copy `source_sha256` and the checked shot starts from its recipe. Give each shot an `areas` object with names for the features you can identify in that shot. For example, a fixed region and a moving feature could use these entries.

```json
{
  "backdrop": {"rect": [0.1, 0.1, 0.3, 0.4]},
  "subject": {"points": [[0, 70, 60], [6, 78, 58]], "radius": 4}
}
```

Choose the coordinates on this edit. A `rect` uses fractions of the frame in left, top, right, bottom order. For `points`, set the top-level `width` to the even pixel width of the pictures you marked. Each point is an ordered `[frame, x, y]` in zero-based pixels. A radius of 4 samples a 9 × 9 square. The minimum radius is 2. Both kinds of area accept a source `key`.

## Evidence

- `study` records the HLG signal and frame changes on a grid with a long side of up to 192 pixels. The cut detector tests both the size and coverage of a change against nearby frames. The proposed list needs visual inspection, especially for similar angles and transitions.
- `meter` samples rectangles every `--step` frames from each shot's start. Each marked point applies only to its own frame.
- See `meter-<area filename without extension>/` in the project folder. `levels.csv` records frame medians on a 0 to 100 signal scale when at least ten pixels reach half selection strength. `levels.json` includes coverage, the median and 10th and 90th percentiles of frame medians, plus pooled RGB and source measurements. Check the samples on the picture before interpreting a spread.
- The `samples` sheets draw the selected pixels in mint inside a gold boundary on the last version. They show every marked point. For rectangles they show the first, middle and last sample plus the one with the fewest matching pixels. Use these views to check placement. Use the proofs to judge color.
- `proof` uses the same 129-point-per-axis tetrahedral tables and window math as `render`. A width below native samples the source before grading. Use `--width 0` on a few frames to check fine edges through the actual 10-bit 4:2:0 conversion. Proofs save in `proof-<view>`. Repeating a view replaces its current sheets.
- For a revision, compare the original and previous master at the start, cuts and end. If a `.qc.json` report is present, the tools also check both file hashes. Matching dimensions and timing alone cannot identify an edit.
- `proof --blind` shuffles all candidates, including a baseline, once for the whole set. Judge the numbered columns across the sequence and record a choice before reading `key.json` beside the sheets. Each run has a fresh directory and a separate key.
- The color model uses a 2.15 power convention internally. Still views map the encoded signal to sRGB with assumed powers of 2.2 (`mid`), 1.961 (`apple`) or 2.4 (`dark`). `review` decodes the graded files through Apple media services for the Mac images. Neutral is a rendering of the original using the engine's starting curve. The HD test uses a separate local 8-bit H.264 transcode and the 2.2 view.
- `review` also prints the locations of inspection sheets for cuts, movement and encode error. `motion` puts two actual masters in sync, with a label strip outside the picture. The comparison is a viewing copy. Use the original-sized master for publishing.

`render` writes fresh sidecars, verifies every decoded presentation timestamp, preserves any partial final frame, and compares all audio tracks. It reports pre-encode versus decoded luma error on a reduced grid for every frame and full-resolution SSIM on the first, selected and last frame of each shot. Those scores measure encoding fidelity. Judge the grade from the pictures.
