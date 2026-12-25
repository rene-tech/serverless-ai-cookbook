import struct
import tempfile
import unittest
from pathlib import Path

from check import check_copper
from trajectory import measure, volume_nm3


class TestExamples(unittest.TestCase):
    def test_frames(self):
        with tempfile.TemporaryDirectory() as folder:
            gro, xtc = Path(folder, 'final.gro'), Path(folder, 'frames.xtc')
            gro.write_text('sample\n1\natom\n1 1 1\n')
            def frame(t):
                return struct.pack('>iiif9fi3f', 1995, 1, 0, t, *([0.] * 9), 1, 0., 0., 0.)
            xtc.write_bytes(frame(1.) + frame(3.))
            self.assertEqual(measure(gro, xtc)['span_ps'], 2.)
            for bad in (b'', frame(1.)[:-1], frame(2.) + frame(1.)):
                xtc.write_bytes(bad)
                with self.assertRaises(ValueError):
                    measure(gro, xtc)
            gro.write_text('sample\n2\natom\natom\n1 1 1\n')
            xtc.write_bytes(frame(1.))
            with self.assertRaises(ValueError):
                measure(gro, xtc)

    def test_copper(self):
        first = dict(step=0, atoms=4, potential_energy=-10)
        final = dict(step=50, atoms=4, potential_energy=-9, temperature=301, total_energy=-8)
        self.assertEqual(check_copper(first, final, 50)['temperature_K'], 301)
        for change in (dict(step=40), dict(atoms=2), dict(temperature=float('nan'))):
            with self.assertRaises(ValueError):
                check_copper(first, {**final, **change}, 50)

    def test_box(self):
        self.assertEqual(volume_nm3([2, 0, 0, 1, 3, 0, 1, 2, 4]), 24)
        self.assertEqual(volume_nm3([1, 2, 3, 0, 1, 4, 5, 6, 0]), 1)
        for box in ([0.] * 9, [float("nan")] * 9):
            with self.assertRaises(ValueError):
                volume_nm3(box)
