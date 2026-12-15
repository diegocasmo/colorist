import argparse
import json
from pathlib import Path
import subprocess

from .media import Movie, digest, require, verify
from .meter import meter
from .proof import APPLE, proof, read_recipe
from .render import render
from .review import motion, review
from .survey import project, survey


def parse_args():
    parser = argparse.ArgumentParser(description="Finish a constant-rate, 10-bit HLG performance edit.")
    tasks = parser.add_subparsers(dest="task", required=True)

    def command(name, help_text):
        cmd = tasks.add_parser(name, help=help_text)
        cmd.add_argument("movie", type=Path, help="Original finished HLG edit")
        return cmd

    command("study", "Scan the timeline and make neutral inspection sheets")
    trials = command("proof", "Compare shot recipes on identical frames")
    trials.add_argument("recipes", type=Path, nargs="+")
    trials.add_argument("--frames", help="Comma-separated frame numbers. Defaults to the study selection")
    trials.add_argument("--view", choices=["mid", "apple", "dark"], default="mid")
    trials.add_argument("--width", type=int, default=540, help="0 for native resolution")
    trials.add_argument("--baseline", type=Path, help="Previous SDR master of the same edit")
    trials.add_argument("--blind", action="store_true", help="Shuffle columns and save the labels in key.json")
    scopes = command("meter", "Measure the same areas in recipes or SDR masters")
    scopes.add_argument("areas", type=Path)
    scopes.add_argument("versions", type=Path, nargs="+")
    scopes.add_argument("--step", type=int, default=6)
    finish = command("render", "Grade at source resolution, copy audio, verify and save")
    finish.add_argument("recipe", type=Path)
    finish.add_argument("-o", "--output", type=Path, required=True)
    for task, help_text in (("verify", "Recheck a master against the source"),
                            ("review", "Inspect Apple playback and a simulated social encode"),
                            ("motion", "Compare two masters in sync with the original audio")):
        cmd = command(task, help_text)
        cmd.add_argument("master", type=Path)
        if task in {"review", "motion"}:
            cmd.add_argument("--baseline", type=Path, required=task == "motion")
    return parser, parser.parse_args()


def main(args):
    movie = Movie.open(args.movie, source=True)
    work, fingerprint = project(movie)
    print(work, flush=True)

    def load(path):
        return read_recipe(path, fingerprint, movie)

    def previous():
        return Movie.open(args.baseline) if args.baseline else None

    if args.task == "study":
        info = survey(movie, work, fingerprint)
        print(json.dumps(info), flush=True)
        pages = proof(movie, work, [load(work / "neutral.json")], info["inspection_frames"],
                      width=270, label="survey")
    elif args.task == "proof":
        if args.frames:
            frames = sorted(set(map(int, args.frames.split(","))))
        else:
            frames = json.loads((work / "survey.json").read_text())["inspection_frames"]
        gamma = {"apple": APPLE, "mid": 2.2, "dark": 2.4}[args.view]
        pages = proof(movie, work, [load(r) for r in args.recipes], frames,
                      width=args.width, gamma=gamma, baseline=previous(), label=f"proof-{args.view}",
                      blind=args.blind)
    elif args.task == "meter":
        readings, destination, sheets = meter(movie, work, fingerprint, args.areas, args.versions, args.step)
        for start, areas in readings.items():
            for area, stats in areas.items():
                values = "  ".join(f"{p.stem} {stats[p.stem]['Y']}" for p in args.versions)
                print(f"f{start:05}  {area:12}  {values}")
        pages = [destination / "levels.json", destination / "levels.csv", *sheets]
    elif args.task == "render":
        result = render(movie, load(args.recipe), work, args.output)
        print(json.dumps(result, indent=2))
        pages = [args.output, args.output.with_suffix(".grade.json"), args.output.with_suffix(".qc.json")]
    else:
        recipe = load(args.master.with_suffix(".grade.json"))
        audit = json.loads(args.master.with_suffix(".qc.json").read_text())
        starts = [s["start"] for s in recipe["shots"]]
        require(audit["source_sha256"] == fingerprint and audit["cuts"] == starts,
                "The saved inspection belongs to a different edit or shot list")
        require(audit["sha256"] == digest(args.master), "The master has changed since inspection")
        if args.task == "verify":
            result = verify(movie, args.master, starts)
            print(json.dumps(result, indent=2))
            return
        master = Movie.open(args.master)
        if args.task == "motion":
            pages = [motion(movie, recipe, master, previous())]
        else:
            pages = review(movie, work, recipe, master, previous())
    print(*pages, sep="\n")


if __name__ == "__main__":
    parser, args = parse_args()
    try:
        main(args)
    except (ValueError, FileNotFoundError, KeyError, subprocess.CalledProcessError) as e:
        parser.exit(1, f"{e}\n")
