---
name: grade
description: Grade a finished HDR edit, review the result and export a new master with the original audio. Use for new videos, shot matching and grade revisions.
---

# Grade

Start with the finished edit and its final audio. Own the creative decisions, comparisons, revisions and export. Aim for soft contrast, natural skin and clear separation between the subject and background. For a guitar performance, check the hands against the instrument and the face against the room. Let this footage guide the palette.

Run commands from the repo root. Set `src` to the supplied video. Use a fresh `out` path beside it, such as `<name>-color-graded.mov`. Keep the original and all existing masters. See [setup and input requirements](../../../CONTROLS.md#setup) before running. If a file is unsupported, state the specific mismatch. Never silently reinterpret its color or change its timing.

## Read the film

1. Run `uv run python -m colorist study "$src"`. Use the printed directory as `work`. Start new trials from copies of its `neutral.json`. Keep the source fingerprint. Derive the shot list, masks and measurements from this edit.
2. Open every page in `$work/survey/`. Inspect the beginning and end, both sides of each proposed cut, exposure changes and fast movement. Check `survey.json` and `timeline.csv` for missed changes. Distinguish camera moves, flashes and held frames from cuts. Inspect dissolves across the overlap. Correct the working shot list, including when the film is a single continuous take.
3. Name what should draw the eye in each take and what distracts from it. Pick a revealing `hero` frame and a frame that challenges the grade. Write a short visual note for the comparison. Preserve intentional changes in lighting.

## Develop and challenge the grade

- Build competing recipes in the working directory using the [controls](../../../CONTROLS.md). Try distinct interpretations of contrast, palette and visual focus. Give each a short title. For a revision, include a previous master with `--baseline "$previous"` only after confirming it is the same edit. A new grade needs no reference.
- Run `uv run python -m colorist proof "$src" "$work/a.json" "$work/b.json"`. Compare versions across each row and continuity down each column. Save promising trials before rerunning. Use `--frames` with comma-separated frame numbers from the current edit to test difficult moments.
- For a close call, repeat the proof with `--blind`. Record the strongest numbered option and the frame that most challenges it before opening `key.json` beside the sheets.
- For recurring subjects, define [measurement areas](../../../CONTROLS.md#measurements) on this footage. Run `uv run python -m colorist meter "$src" "$work/areas.json" "$work/a.json" "$work/b.json"`. Inspect the sample sheets and time series. Test readings on other frames and with different regions or marked points. A subject leaving a rectangle can change a reading. Preserve real lighting changes even if they increase the spread.
- Shape exposure per take. Test a shared look, then trim local color, levels and spill where needed. Remove individual corrections to see whether they help. Compare a simpler version. Use `--width 0` to inspect detail, faces, highlights, shadows and smooth gradients at native resolution. Check adjacent frames around movement and mask edges. Inspect the cut pairs in order.
- Revisit the strongest alternative under `--view apple` and `--view dark`. Judge each viewing condition separately. Resolve visible problems and repeat until further trials offer no meaningful gain. Make the choice independently.

## Finish

1. Run `uv run python -m colorist render "$src" "$work/grade.json" -o "$out"` with the chosen recipe. The renderer verifies picture timing, cut keyframes, format, audio payloads and decoded samples. Read the quality report and inspect the frame with the largest encoding error.
2. Run `uv run python -m colorist review "$src" "$out"` with the same baseline if used. Open the comparison, HD and Mac stills and all review sheets. Check difficult frames, cuts and fast passages on the delivered encode. If a fault survives, adjust the recipe and render from the source to a fresh path.
3. If comparing a revision, run `uv run python -m colorist motion "$src" "$out" --baseline "$previous"` and inspect the synchronized comparison. Keep the master, recipe, report and comparisons together. Report what changed, the frames that support the choice and what was verified. Describe the HD transcode as a local simulation. Claim testing on a phone, published service or calibrated display only when performed.
