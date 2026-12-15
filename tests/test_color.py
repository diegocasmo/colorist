from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from colorist.color import STOPS, NEUTRAL, inverse_hlg, scene, spline, transform, qualify
from colorist.recipe import processor, write_plan, validate, window_values


class ColorTests(unittest.TestCase):
    def test_hlg_reference_values_and_monotone_tone(self):
        np.testing.assert_allclose(inverse_hlg(np.array([0, .5, 1.])), [0, 1/12, 1], atol=1e-7)
        np.testing.assert_allclose(spline(STOPS, NEUTRAL), NEUTRAL)
        self.assertTrue(np.all(np.diff(spline(np.linspace(-12, 6, 10000), NEUTRAL)) > 0))

    def test_neutrals_and_full_gamut(self):
        ramp = np.tile(np.linspace(0, 1, 1024)[:, None], 3)
        result = transform(ramp, {})[:, :3]
        self.assertLess(np.ptp(result, axis=1).max(), 1e-6)
        self.assertGreaterEqual(np.diff(result[:, 0]).min(), 0)
        primaries = np.vstack([np.eye(3), 1-np.eye(3)])
        saturated = transform(primaries, {"saturation": 1.5})[:, :3]
        self.assertTrue(np.isfinite(saturated).all())
        self.assertTrue((saturated >= 0).all() and (saturated <= 1).all())
        self.assertTrue(np.all(saturated[:3].argmax(axis=1) == np.arange(3)))

    def test_hue_wrap_and_protection_of_near_neutrals(self):
        stops = np.array([0, 0, 0, -9, 0.])
        chroma = np.array([.2, .2, .2, .2, .003])
        hue = np.array([359, 2, 140, 358, 0.])
        weights = qualify({"hue": [0, 5, 20]}, stops, hue, chroma)
        np.testing.assert_allclose(weights, [1, 1, 0, 0, 0])
        _, _, c = scene(np.array([[.502, .501, .502]]))
        self.assertLess(c.item(), .005)

    def test_matte_does_not_follow_its_own_correction(self):
        pixels = np.array([[.65, .44, .33], [.48, .6, .93]])
        grade = {"key": {"hue": [44, 15, 44]}}
        adjusted = {**grade, "bands": [{"rotate": 110, "exposure": 1}]}
        np.testing.assert_array_equal(transform(pixels, grade)[:, 3], transform(pixels, adjusted)[:, 3])

    def test_track_interpolation(self):
        w = {"ellipse": [.2, .4, .1, .2], "track": [[10, .2, .4], [20, .6, .2]]}
        np.testing.assert_allclose(window_values(w, 15)[1:3], [.4, .3])
        np.testing.assert_allclose(window_values(w, 0)[1:3], [.2, .4])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.recipe = {"source_sha256": "fixture", "title": "Trial", "look": {}, "shots": [{"start": 0}]}

    def test_reject_broken_recipe(self):
        for bad in [
            {"start": 1}, {"start": 0, "grade": {"expousre": -.5}},
            {"start": 0, "grade": {"balance": [0, 0, float("nan")]}},
            {"start": 0, "grade": {"tone": [.3] * len(STOPS)}},
            {"start": 0, "grade": {"bands": [{"hue": [0, 20, 10]}]}},
            {"start": 0, "windows": [{"gradient": [1, 1, 1, 1]}]},
            {"start": 0, "windows": [{"ellipse": [1, 1, .5, .5], "keyed": True}]},
            {"start": 0, "windows": [{"ellipse": [1, 1, .5, .5], "track": [[12, 0, 0]]}]},
        ]:
            with self.subTest(shot=bad), self.assertRaises(ValueError):
                validate({**self.recipe, "shots": [bad]}, "fixture", 10)
        with self.assertRaisesRegex(ValueError, "different edit"):
            validate(self.recipe, "new", 20)
        with self.assertRaises(ValueError):
            validate({**self.recipe, "shots": [{"start": 0}, {"start": 0}]}, "fixture", 10)

    def test_native_lut_channels_cuts_and_sparse_proofs(self):
        self.recipe["shots"] += [{"start": 2, "grade": {"exposure": 1}},
                                 {"start": 4, "windows": [{"gradient": [0, 0, 1, 0], "exposure": -.8}]}]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            proc = processor(folder)
            samples = np.array([[.4, .3, .8], [.72, .62, .46], [.3, .7, .4], [1, 1, 1]])
            pixels = np.round(samples.T[[1, 2, 0]] * 65535).astype("<u2")

            def run(frames):
                plan = write_plan(self.recipe, frames, folder, 33)
                data = subprocess.check_output([proc, "4", "1", plan, "2"], input=pixels.tobytes() * len(frames))
                return np.frombuffer(data, dtype="<u2").reshape(-1, 3, 4)[:, [2, 0, 1]].transpose(0, 2, 1)

            full = run(range(6))
            np.testing.assert_array_equal(full[[0, 2, 5]], run([0, 2, 5]))
            np.testing.assert_array_equal(full[0], full[1])
            np.testing.assert_allclose(full[0] / 65535, transform(samples, {})[:, :3], atol=.003)
            self.assertTrue(np.all(full[2] > full[1]))
            self.assertLess(full[4, 3, 0], full[0, 3, 0] * .85)
            for payload in [pixels.tobytes(), pixels.tobytes() * 4]:
                result = subprocess.run([proc, "4", "1", folder / "frames.txt", "1"], input=payload,
                                        capture_output=True)
                self.assertNotEqual(result.returncode, 0)
