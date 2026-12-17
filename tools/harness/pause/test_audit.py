import unittest

from audit import cadence, pictures


class Camera(unittest.TestCase):
    def test_exact_threshold_and_startup(self):
        start = 1_000_000_000
        grabs = [i * 16_667_000 for i in range(200)]
        grabs[1] += 10_000_000
        grabs[70] += 8_332_000
        self.assertTrue(cadence(grabs, grabs, start)["passed"])
        grabs[70] += 1000
        result = cadence(grabs, grabs, start)
        self.assertFalse(result["passed"])
        self.assertEqual(result["firstLate"], 70)

    def test_skipped_slot_and_packet_shift(self):
        grabs = [i * 16_667_000 for i in range(200)]
        shifted = grabs[:90] + grabs[91:]
        self.assertFalse(cadence(shifted, shifted, grabs[1])["passed"])
        with self.assertRaisesRegex(ValueError, "mux drift"):
            cadence(grabs, [t+1_000_001 for t in grabs], grabs[1])

    def test_grab_zero_judged(self):
        grabs = [i * 16_667_000 for i in range(200)]
        grabs[1:] = [v - 9_000_000 for v in grabs[1:]]
        result = cadence(grabs, grabs, 1_000_000_000)
        self.assertFalse(result["passed"])
        self.assertEqual(result["firstLate"], 0)

    def test_trim(self):
        origin = 13_000_000_000
        grabs = [i * 16_667_000 for i in range(200)]
        master = dict(grabs=grabs, rgb=list(range(len(grabs))), origin=origin)
        self.assertEqual(pictures(master, origin, origin + 2_000_000_000), list(range(15,105)))
        with self.assertRaisesRegex(ValueError, "picture interval"):
            pictures(master, origin, origin + 100_000_000)


if __name__ == "__main__":
    unittest.main()
