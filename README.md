# Colorist

Give the agent a finished HDR guitar edit with its final mix. Ask it to `$grade` the movie. It studies the cuts, renders competing grades, matches the performance across angles and inspects the export. The [skill](.agents/skills/grade/SKILL.md) describes the creative decisions. The code renders and measures them.

[029 / Blue Room](studies/029/README.md) shows why the lamp match failed and how I chose the palette. The recipe belongs to that exact edit. The footage and visual comparisons stay local.

## Setup

Use this Apple Silicon Mac with [Homebrew](https://brew.sh), [mise](https://mise.jdx.dev) and Apple's command line tools. Run `./setup.sh`. Run the tests with `uv run python -m unittest discover -v`.

## Delivery

- Input is a finished, upright, square-pixel, constant-rate, 10-bit HLG BT.2020 edit in video range, with one picture track starting at zero. Dolby Vision 8.4 footage uses its HLG base layer. The engine rejects unrecognized transfers and variable frame timing.
- The master is a Rec.709 SDR Main 10 HEVC MOV at the original size, rate and presentation times. The audio streams are copied. The renderer checks the compressed or PCM payload, decoded samples, format and timing before publishing the file locally.
- The master sits beside its `.grade.json` settings, `.qc.json` report, a comparison JPEG and an offline HTML viewer. A revision can include a synchronized `_compare.mov` with the previous grade on the left. The HD viewing test is a local H.264 simulation. The Mac check uses AVFoundation and ColorSync on the encoded movie.
- Working files live in `.colorist/<source>-<hash>/` beside the input. Keep the recipe and reports with the delivery. The source and existing masters stay intact.

## Reproduce 029

From the repository root with the original movie and prior master in place, choose an unused output name.

```sh
src=029-video-raw.mov
prior=029-video-color-graded-codex.mov
out=029-reprint.mov

uv run python -m colorist study "$src"
uv run python -m colorist proof "$src" studies/029/grade.json --baseline "$prior"
uv run python -m colorist render "$src" studies/029/grade.json -o "$out"
uv run python -m colorist verify "$src" "$out"
uv run python -m colorist meter "$src" studies/029/areas.json "$prior" "$out" --step 4
uv run python -m colorist meter "$src" studies/029/marks.json "$prior" "$out"
uv run python -m colorist review "$src" "$out" --baseline "$prior"
uv run python -m colorist motion "$src" "$out" --baseline "$prior"
```

See the [controls](CONTROLS.md) to build a grade for a new film. For sandboxed runs after setup, `uv run --no-cache --offline --frozen python` uses the installed environment without writing the shared cache. The Apple decode needs permission to use native media services.
