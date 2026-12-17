import io
import unittest

from build import once
from review import frames

FIRST = b"D\t1\t1\t4\t6\t1\t1\n"
SWAP = b"S\t1\t2\t6\t1\t6\t0\t34=1\t100=1\n"


def parse(raw):
    return list(frames(io.BytesIO(raw)))


class TestPM4(unittest.TestCase):
    def test_ordered_and_reset(self):
        pair = FIRST + SWAP
        a, b = parse(pair + pair.replace(b"D\t1", b"D\t2").replace(b"S\t1", b"S\t2"))
        self.assertEqual(a["draw_sequence"], b["draw_sequence"])
        self.assertEqual(b["indexed"], 1)
        self.assertEqual(b["opcodes"], {34: 1, 100: 1})
        self.assertEqual(b["primitives"], {4: 1})

    def test_bad_draw(self):
        for bad in (FIRST[:-2]+b"0\n", FIRST.replace(b"4", b"64"),
                    FIRST.replace(b"6", b"65536"), FIRST.replace(b"D\t1", b"D\t2")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad+SWAP)

    def test_lost_record_or_header(self):
        for bad in (SWAP, FIRST, FIRST+SWAP[:-1], FIRST+SWAP+SWAP, b"X\t1\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad)

    def test_accounting(self):
        for bad in (b"100=1", b"34=1\t100=2", b"34=1\t34=1", b"128=1\t100=1", b"43=1\t100=1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(FIRST + SWAP.replace(b"34=1\t100=1", bad))

    def test_patch_is_unique(self):
        for src in ("", "testtest"):
            with self.assertRaises(ValueError):
                once(src, "test", "new")


if __name__ == "__main__":
    unittest.main()
