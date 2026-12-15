import unittest
from pathlib import Path
import tempfile

import numpy as np

from colorist.meter import metering, overlay


class MeterTests(unittest.TestCase):
    def setUp(self):
        source = np.full((5, 3, 4, 8), 16000, dtype=np.uint16)
        source[:, :, :, :4] = 42000
        candidate = 65535 - source
        self.signals = {"source": source, "a": source, "b": candidate}
        self.probe = {"rect": [0, 0, 1, 1], "key": {"stops": [0, 1, 3, 4]}}

    def test_keys_are_evaluated_on_the_source(self):
        data, rows = metering(self.signals, {"shirt": self.probe}, 0, 5, 2)
        self.assertEqual(data["shirt"]["frames"], 3)
        self.assertGreater(data["shirt"]["a"]["Y"], 60)
        self.assertLess(data["shirt"]["b"]["Y"], 40)
        self.assertEqual([r[3] for r in rows], [0, 2, 4, 0, 2, 4])
        self.assertEqual({r[4] for r in rows}, {16})

    def test_bad_measurements_cannot_look_like_success(self):
        for item in [{"key": {"chromaa": [0, 1, 2, 3]}}, {"rect": [-1, 0, 1, 1]},
                     {"key": {"stops": [-12, -10, -9, -8]}}]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                metering(self.signals, {"wall": {**self.probe, **item}}, 0, 5, 1)

    def test_sparse_samples_follow_only_the_marked_frames(self):
        source = np.full((2, 3, 10, 20), 16000, dtype=np.uint16)
        movie = np.zeros_like(source)
        movie[0, :, 2:7, 1:6] = 65535
        movie[1, :, 2:7, 14:19] = 32768
        probe = {"radius": 2, "points": [[11, 3, 4], [30, 16, 4]]}
        data, rows = metering({"source": source, "film": movie}, {"cheek": probe},
                              10, 31, 6, {11: 0, 30: 1})
        self.assertEqual(data["cheek"]["sampled"], 2)
        self.assertEqual(data["cheek"]["film"]["Y"], 75)
        self.assertEqual([r[3:5] for r in rows], [[11, 25], [30, 25]])
        self.assertAlmostEqual(rows[0][-1], 100, places=2)
        self.assertAlmostEqual(rows[1][-1], 50, places=2)

    def test_rejects_bad_point_placement(self):
        source = np.full((5, 3, 8, 8), 16000, dtype=np.uint16)
        probe = {"radius": 2, "points": [[1, 2, 2]]}
        for changes in [{"points": [[3, 2, 2], [1, 2, 2]]}, {"points": [[5, 2, 2]]},
                        {"points": [[1, 2, 0]]}, {"points": [[0, 6, 2]]},
                        {"points": [[1, 2.5, 2]]}, {"radius": 1}, {"radius": True},
                        {"points": []}, {"rect": [0, 0, 1, 1]}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                metering({"source": source}, {"cheek": {**probe, **changes}}, 0, 5, 2)

    def test_masks_show_the_selected_pixels_without_changing_the_reading(self):
        movie = np.zeros((3, 10, 12), dtype=np.uint16)
        probe = {"radius": 2, "points": [[5, 9, 7]]}
        hits = np.zeros((5, 5), dtype=bool)
        hits[2, 3] = True
        image = overlay(movie, probe, 0, hits)
        self.assertGreater(image[-3, -2, 1], 100)
        self.assertFalse(image[-3, -3].any())
        self.assertFalse(movie.any())

        tiles = []
        with tempfile.TemporaryDirectory() as folder:
            measured = metering(self.signals, {"shirt": self.probe}, 0, 5, 1,
                                  preview=(Path(folder), tiles, self.signals["b"]))
            self.assertEqual(measured, metering(self.signals, {"shirt": self.probe}, 0, 5, 1))
            self.assertEqual(len(tiles), 3)
            self.assertTrue(all(path.is_file() and "16 px" in label for path, label in tiles))
