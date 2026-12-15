---
name: grade
description: Grade Diego's finished HDR guitar edits. Use when asked to color grade, match takes, revise a grade or deliver a cinematic video. Handle the creative work, visual review, audio preservation and export.
---

# Grade

Work from the original finished edit with final audio. Own the decisions. Diego values soft contrast, believable skin, a guitar that reads clearly against the hands and a room that supports the performance. Discover the palette in this film. A reference can help test a choice. A previous recipe only describes its own edit.

Run commands from the repo root. The [controls](../../../CONTROLS.md) cover the settings. [029](../../../studies/029/README.md) shows how the experiments changed a grade.

## Read the film

1. Run `uv run python -m colorist study "$src"`. Set `work` to the printed directory. Use `uv run --no-cache --offline --frozen python` if the sandbox blocks the shared uv cache.
2. Open **every** page in `$work/survey/`. Inspect the beginning and end, both sides of each proposed cut, exposure changes and fast movement. Check `survey.json` and `timeline.csv` for other changes. Distinguish a strum, camera move, held frame or flash from an edit. Correct the shot list in the working recipe. For a dissolve, inspect the overlap before deciding how to handle it.
3. Name what should draw the eye in each take and what distracts from it. Pick a revealing `hero` frame and a separate stress frame. Write a short, specific note for the comparison. Judge skin and wood in their actual light. Keep intentional changes, including the lift when a face turns toward a light.

## Develop and challenge the grade

- Start from the neutral survey. Build competing JSON recipes in the working directory. Try meaningfully different interpretations of contrast, palette and where to direct attention. Give each a short title. If there is an earlier master of this exact edit, include it with `--baseline "$previous"`.
- Run `uv run python -m colorist proof "$src" "$work/a.json" "$work/b.json"`. Inspect the contact sheets across each row for differences and down each column for continuity. Save promising trials before rerunning. Use `--frames 50,51,52` with actual frame numbers for this film. Compare in one viewing condition at a time.
- For a close call, run the same proof with `--blind`. Compare the numbered options in sequence. Note the strongest choice and the frame that most challenges it before opening `key.json` beside the sheets. Each run shuffles independently.
- Write source-specific rectangles and keys for recurring subjects when comparing their levels. Run `uv run python -m colorist meter "$src" "$work/areas.json" "$work/a.json" "$work/b.json" --step 4`. Open the sample sheets to see which pixels counted. Check coverage and the time series. A hand moving out of a rectangle can move a reading. Test the reading again on different frames, with a wider or narrower region, or with [points you marked by eye](../../../studies/029/marks.json) on a moving feature. Preserve natural changes even if that increases a spread.
- Shape exposure per take. Test a shared look, then trim local color, levels and spill only where needed. Check what happens when you remove a correction. Compare a simpler version. Inspect the face, fingers, frets, fabric, shadows, practical lights and smooth walls at native resolution with `--width 0`. Check adjacent frames where hands cross the instrument or a moving correction crosses an edge. Inspect the cut pairs in order.
- Revisit the strongest alternative under `--view apple` and `--view dark`. Keep the choice that survives the sequence. Rework visible problems and stop when further trials offer no meaningful gain. Do not request a vote on experiments you can resolve.

## Finish

1. Render from the HDR edit with `uv run python -m colorist render "$src" "$work/grade.json" -o "$out"`. Use the chosen recipe path and a fresh MOV name. Keep trials inside the work folder until selected. A render verifies the decoded picture timeline, cut keyframes, format, original audio streams and decoded samples. Read the QC report and inspect the worst frame.
2. Run `uv run python -m colorist review "$src" "$out"` with the same baseline when available. Open the comparison and the decoded HD and Mac stills. Inspect the actual master on difficult frames as well as the selected stills. Check all cut pairs and fast passages on the delivered encode. If a fault survives, correct the recipe and render again from the source.
3. For a revision, run `uv run python -m colorist motion "$src" "$out" --baseline "$previous"` and inspect the synchronized comparison. Leave the master, recipe, QC and comparisons together. Report the files, what visibly improved, what was verified and any limits. Describe the HD transcode as a local simulation. Never imply a physical phone, service upload or calibrated monitor was tested unless it was.
