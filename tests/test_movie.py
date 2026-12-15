import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from colorist.media import FFMPEG, Movie, audio_fingerprint, check_reference, select, verify
from colorist.meter import meter
from colorist.proof import blind_columns, proof, read_recipe
from colorist.render import render
from colorist.review import inspection_rows, motion, stress
from colorist.survey import boundaries, project, samples, survey


def fixture(path, *, short_tail=False, rate="24", sdr=False, size="90x160",
            colors=("0x173e8b", "0xe1906c", "0x173e8b")):
    # The first and last shots share a color. A histogram of the entire movie cannot
    # tell how many times the lighting changes.
    sources = []
    for color in colors:
        sources.extend(["-f", "lavfi", "-i", f"color=c={color}:size={size}:r={rate}"])
    hdr = ("bt709", "bt709", "bt709") if sdr else ("bt2020", "arib-std-b67", "bt2020nc")
    filters = (f"[0:v]trim=end_frame=8[a];[1:v]trim=end_frame=8[b];[2:v]trim=end_frame=8[c];"
               f"[a][b][c]concat=n=3:v=1:a=0,format=yuv420p10le,"
               f"setparams=range=tv:color_primaries={hdr[0]}:color_trc={hdr[1]}:colorspace={hdr[2]}[v]")
    special = (["-bsf:v", "setts=pts=PTS:dts=DTS:time_base=1/48000:prescale=1:"
                "duration='if(eq(PTS,46000),1729,DURATION)'"] if short_tail else [])
    params = f"log-level=error:colorprim={hdr[0]}:transfer={hdr[1]}:colormatrix={hdr[2]}"
    subprocess.run([*FFMPEG, *sources, "-f", "lavfi", "-i", "sine=frequency=683:sample_rate=48000",
                    "-filter_complex", filters, "-map", "[v]", "-map", "3:a",
                    "-af", "atrim=end_sample=" + ("47729" if short_tail else "48000"),
                    "-c:a", "pcm_s24le", "-c:v", "libx265", "-tag:v", "hvc1", "-preset", "ultrafast",
                    "-x265-params", params, "-r", rate, "-fps_mode", "cfr",
                    "-video_track_timescale", "48000", "-movie_timescale", "48000", *special, path], check=True)


class MovieTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "My edit.mov"

    def test_new_edit_with_same_filename_gets_its_own_shot_list(self):
        fixture(self.source, size="320x320")
        first = Movie.open(self.source, source=True)
        old_work, old_hash = project(first)
        self.assertEqual(survey(first, old_work, old_hash)["proposed_cuts"], [8, 16])
        self.source.rename(self.root / "Previous edit.mov")
        fixture(self.source, size="320x320", colors=("0x416952",) * 3)
        current = Movie.open(self.source, source=True)
        work, signature = project(current)
        self.assertNotEqual(work, old_work)
        self.assertEqual(survey(current, work, signature)["proposed_cuts"], [])
        draft = read_recipe(work / "grade.json", signature, current)
        self.assertEqual([s["start"] for s in draft["shots"]], [0])
        self.assertEqual(draft["look"], {})
        with self.assertRaisesRegex(ValueError, "different edit"):
            read_recipe(old_work / "grade.json", signature, current)

    def test_hd_preview_keeps_square_pixels_after_rounding(self):
        fixture(self.source, size="400x224", sdr=True)
        master = Movie.open(self.source)
        preview = stress(master, self.root)
        self.assertEqual(preview.size, (1928, 1080))
        self.assertEqual(preview.video["sample_aspect_ratio"], "1:1")
        self.assertEqual(preview.count, master.count)

    def test_survey_extremes_and_cut_pairs(self):
        stats = np.zeros((20, 6))
        stats[:, 5] = .4
        stats[4, :2] = (.14, .09)
        stats[10, :2] = (.2, .65)
        stats[13, 5] = .7
        stats[16, 5] = .2
        self.assertEqual(boundaries(stats), [0, 10])
        self.assertTrue({10, 13, 16, 19} <= set(samples(stats, 10, 20)))
        self.assertEqual(samples(stats, 4, 5), [4])

    def test_blind_sheet_has_one_key_for_all_frames_including_reference(self):
        names = ["Reference", "Warm", "Warm"]
        columns = [[self.root / folder / frame for frame in ("1.png", "8.png")]
                   for folder in ("reference", "01", "02")]
        labels, pictures = blind_columns(self.root, names, columns)
        key = json.loads((self.root / "key.json").read_text())
        self.assertEqual(labels, ["Option 1", "Option 2", "Option 3"])
        self.assertCountEqual(pictures, columns)
        for label, column in zip(labels, pictures):
            self.assertEqual(key[label]["title"], names[columns.index(column)])
            self.assertEqual({p.parent.name for p in column}, {key[label]["folder"]})
        with self.assertRaisesRegex(ValueError, "at least two"):
            proof(None, self.root, [{}], [0], blind=True)

    def test_long_motion_selection(self):
        frames = [*range(0, 340, 2), *range(340, 400)]
        raw = np.arange(400, dtype="<u2").tobytes()
        data = subprocess.check_output([*FFMPEG, "-f", "rawvideo", "-s", "1x1", "-pix_fmt", "gray16le",
                                        "-i", "-", "-vf", select(frames), "-fps_mode", "passthrough",
                                        "-f", "rawvideo", "-"], input=raw)
        self.assertEqual(np.frombuffer(data, dtype="<u2").tolist(), frames)

    def test_motion_review_includes_short_takes_and_worst_frame(self):
        stats = np.zeros((15, 6))
        stats[6, 0] = .4
        stats[9, 0] = .2
        recipe = {"shots": [{"start": n} for n in (0, 1, 9)]}
        groups = [(k, list(ids)) for k, ids in inspection_rows(stats, recipe, 14)]
        self.assertIn(("Motion", [0]), groups)
        self.assertIn(("Motion", [4, 5, 6, 7, 8]), groups)
        self.assertIn(("Cut", [7, 8, 9, 10, 11]), groups)
        self.assertIn(("Encode", [12, 13, 14]), groups)

    def test_render_and_verify(self):
        fixture(self.source, short_tail=True)
        movie = Movie.open(self.source, source=True)
        self.assertEqual(movie.count, 24)
        self.assertEqual(movie.video["duration_ts"], 47729)
        work, signature = project(movie)
        info = survey(movie, work, signature)
        self.assertEqual(info["proposed_cuts"], [8, 16])
        recipe = json.loads((work / "grade.json").read_text())
        recipe["title"] = "A"
        recipe["shots"][1]["grade"] = {"exposure": -.5}
        (work / "grade.json").write_text(json.dumps(recipe))
        survey(movie, work, signature)
        self.assertEqual(json.loads((work / "grade.json").read_text()), recipe)
        output = self.root / "Master.mov"
        qc = render(movie, recipe, work, output)
        self.assertEqual(qc["frames"], 24)
        self.assertEqual(qc["audio"][0]["packets"], audio_fingerprint(movie, 0)["packets"])
        self.assertGreater(qc["encode"]["ssim_mean"], .98)
        self.assertLess(qc["encode"]["max_frame_luma_mae"], .01)
        self.assertEqual(verify(movie, output, [0, 8, 16])["sha256"], qc["sha256"])
        pages = proof(movie, work, [recipe], [7, 8, 15, 16], baseline=Movie.open(output))
        self.assertTrue(pages[0].stat().st_size > 1000)
        previous = Movie.open(output)
        other = self.root / "Other edit.mov"
        fixture(other, short_tail=True, colors=("0x416952",) * 3)
        with self.assertRaisesRegex(ValueError, "different edit"):
            check_reference(Movie.open(other, source=True), previous)
        pair = Movie.open(motion(movie, recipe, previous, previous))
        self.assertEqual(pair.size, (180, 184))
        self.assertEqual(pair.pts, movie.pts)
        self.assertEqual(audio_fingerprint(pair, 0), audio_fingerprint(movie, 0))
        with self.assertRaisesRegex(ValueError, "already exists"):
            motion(movie, recipe, previous, previous)
        with self.assertRaisesRegex(ValueError, "new output"):
            render(movie, recipe, work, output)
        with self.assertRaisesRegex(ValueError, "new output"):
            render(movie, recipe, work, self.source)

    def test_fractional_rate_and_audio(self):
        fixture(self.source, rate="24000/1001", size="320x180")
        movie = Movie.open(self.source, source=True)
        self.assertEqual(movie.pts[-1], 23 * 2002)
        work, signature = project(movie)
        recipe = {"source_sha256": signature, "title": "Neutral", "look": {}, "shots": [{"start": 0}]}
        output = self.root / "Master.mov"
        qc = render(movie, recipe, work, output)
        self.assertEqual(qc["rate"], "24000/1001")
        self.assertEqual(qc["encode"]["grid"], [192, 108])
        self.assertEqual(Movie.open(output).pts, movie.pts)
        bad = self.root / "bad.mov"
        subprocess.run([*FFMPEG, "-i", output, "-c:v", "copy", "-af", "volume=0", "-c:a", "pcm_s24le",
                        "-movie_timescale", "48000", "-video_track_timescale", "48000", bad], check=True)
        with self.assertRaisesRegex(ValueError, "Audio"):
            verify(movie, bad, [0])

    def test_mixed_audio_and_marks_on_a_rendered_movie(self):
        fixture(self.source)
        edit = self.root / "Mix.mov"
        subprocess.run([*FFMPEG, "-i", self.source, "-map", "0:v", "-map", "0:a", "-map", "0:a",
                        "-c", "copy", "-c:a:1", "aac", "-movie_timescale", "48000", edit], check=True)
        movie = Movie.open(edit, source=True)
        work, signature = project(movie)
        settings = {"source_sha256": signature, "title": "Test", "look": {}, "shots": [{"start": 0}]}
        grade = work / "test.json"
        grade.write_text(json.dumps(settings))
        output = self.root / "With both tracks.mov"
        report = render(movie, settings, work, output)
        self.assertEqual([a["codec_name"] for a in report["audio"]], ["pcm_s24le", "aac"])
        for i in range(2):
            self.assertEqual(audio_fingerprint(movie, i), report["audio"][i])

        marks = work / "marks.json"
        marks.write_text(json.dumps({"source_sha256": signature, "width": 54,
                                     "shots": [{"start": 0, "areas": {
                                         "patch": {"points": [[1, 12, 30], [9, 28, 70]], "radius": 4},
                                         "frame": {"rect": [0, 0, 1, 1]},
                                     }}]}))
        stats, dest, pages = meter(movie, work, signature, marks, [grade, output], 5)
        self.assertEqual(stats[0]["frame"]["sampled"], 5)
        self.assertEqual(stats[0]["patch"]["frames"], 2)
        self.assertAlmostEqual(stats[0]["patch"][output.stem]["Y"], stats[0]["patch"]["test"]["Y"], delta=.4)
        self.assertTrue(all(p.is_file() for p in [dest / "levels.csv", dest / "levels.json", *pages]))
        self.assertEqual(len(pages), 1)

    def test_no_hdr_guess_on_sdr(self):
        fixture(self.source, sdr=True)
        with self.assertRaisesRegex(ValueError, "HLG"):
            Movie.open(self.source, source=True)
