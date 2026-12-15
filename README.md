# Colorist

## Grade a new video

1. Put your finished HDR video (10-bit HLG) with final audio in the `colorist` folder, next to this README.
2. Open that folder in Codex and send this prompt with your filename.

```text
$grade 030-video-raw.mov
```

Codex grades each take, checks the cuts and saves a new MOV, a comparison and a quality report beside the original. The audio stays unchanged.

[Setup](CONTROLS.md#setup) · [Grading workflow](.agents/skills/grade/SKILL.md) · [029 example](studies/029/README.md)
