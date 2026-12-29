# Copyright (c) 2026 WebWalker3D. All Rights Reserved.
#
# The contents of this file are subject to the Common Public Attribution License
# Version 1.0 (the "License"); you may not use this file except in compliance with
# the License. You may obtain a copy of the License at
# https://github.com/WebWalker3D/Kairoify/blob/main/LICENSE. The License is based on
# the Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to
# cover use of software over a computer network and provide for limited attribution
# for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
#
# Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
#
# The Original Code is Kairoify. The Initial Developer of the Original Code is
# WebWalker3D. Attribution information: see NOTICE.md.

"""Renderer and analysis tests, using synthetic input without an audio device."""

import struct
import unittest
import unittest.mock
from tui import Art, MODES
from visuals import SCENES


class Visuals(unittest.TestCase):
    def test_scenes(self):
        self.assertEqual(len(MODES), 26)
        art = Art()
        self.assertEqual(MODES[art.mode], "Duck Rave")
        for index, name in enumerate(MODES):
            with self.subTest(name=name):
                art.switch(index)
                art.silence()
                for w, h, u in [(10, 3, 0), (100, 25, 0.5), (52, 12, 1)]:
                    if u:
                        art.spectrum([-14] * 96)
                        art.audio.samples(struct.pack("<ff", 0.1, -0.5) * 192, 2, 48000)
                    art.aim(u, u)
                    art.tick(0.8, False)
                    cells = {}

                    def put(y, x, ch, color):
                        self.assertTrue(0 <= y < h and 0 <= x < w)
                        cells[x, y] = ch

                    art.draw(put, 0, 0, w, h, False)
                    self.assertFalse(art.error, art.error)
                    if u == 0.5:
                        self.assertTrue(cells)
                art.burst()
                art.tick(0.05, True)
                art.draw(put, 0, 0, w, h, False)
                self.assertFalse(art.error, art.error)

    def test_audio(self):
        art = Art()
        art.audio.samples(struct.pack("<ff", 0.0, 0.75) * 128, 2, 48000)
        for i in range(4):
            art.spectrum([-75] * 96)
            art.tick(0.5, False)
            art.spectrum([-10] + [-75] * 95)
            f = art.audio.frame(art, 0.05, i * 0.5)
            self.assertTrue(f.beat)
            self.assertFalse(art.audio.frame(art, 0.05, i * 0.5).beat)
        self.assertEqual(f.bpm, 120)
        self.assertGreater(f.balance, 0.99)
        self.assertAlmostEqual(f.peak, 0.75)
        self.assertGreater(f.bass, f.mid)
        self.assertEqual(f.treble, 0)
        art.silence()
        self.assertEqual(len(art.audio.frame(art, 0.1, 0).pcm), 0)

    def test_shuffle(self):
        a = Art()
        a.load(1)
        a.draw(lambda *x: None, 0, 0, 60, 12, False)
        mode = a.mode
        a.shuffle = True
        a.load(1)
        self.assertEqual(a.mode, mode)
        a.load(2)
        self.assertNotEqual(a.mode, mode)
        self.assertIsNotNone(a.previous)
        a.tick(0.7, False)
        self.assertIsNone(a.previous)
        mode = a.mode
        a.metadata("First")
        a.metadata("First")
        self.assertEqual(a.mode, mode)
        a.metadata("Second")
        self.assertNotEqual(a.mode, mode)

    def test_plugin_failure(self):
        def broken(c, f, s):
            raise ValueError("bad plugin")

        a = Art()
        with unittest.mock.patch.dict(SCENES, {"Duck Rave": broken}):
            a.draw(lambda *x: None, 0, 0, 60, 12, False)
            self.assertIn("bad plugin", a.error)
        a.switch(0)
        self.assertFalse(a.error)


if __name__ == "__main__":
    unittest.main()
