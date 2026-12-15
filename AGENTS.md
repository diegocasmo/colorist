# Colorist

For video grading, follow the [grade skill](.agents/skills/grade/SKILL.md).

## Skills

- One job per skill, in `.agents/skills/<name>/SKILL.md`.
- Plain names. Frontmatter holds only `name` (same as the folder) and `description`.

## Rules

- Install tools with `./setup.sh` and run Python with `uv run`.
- Keep the original and all delivered masters. Write a new version for each revision.
- Use the local HD simulation for publishing checks unless Diego asks for an upload.
