import hashlib
import io
import unittest

import continuous
import check_ram

from audit import cadence, pictures, step_windows, first_change


class FrameStep(unittest.TestCase):
    def setUp(self):
        self.samples, self.calls = [], []
        frame = 0
        for i, target in enumerate((2, 3, 6, 56, 57, 60, 596, 597, 600)):
            if target == 596:
                frame += 210
            count = target-frame
            self.calls.append(dict(name="step", args=dict(count=count), failed=False,
                                   start_ns=i*2_000_000_000, end_ns=i*2_000_000_000+100_000_000,
                                   result=dict(frame=target, frame_before=frame, state="frozen",
                                               requested=count, completed=count, unit="frames",
                                               status="completed")))
            frame = target
            self.samples.extend([dict(frame=frame, game=frame)]*2)
        self.calls.append(dict(name="stop", start_ns=18_000_000_000))
        self.master = dict(origin=0, grabs=[i*16_667_000 for i in range(1200)],
                           rgb=[i//120 for i in range(1200)])

    def test_plateaus(self):
        windows = step_windows(self.master, self.samples, self.calls)
        self.assertEqual([w["frame"] for w in windows], [2,3,6,56,57,60,596,597,600])
        self.assertTrue(all(w["passed"] for w in windows))
        self.master["rgb"][30] = 1
        self.assertFalse(step_windows(self.master, self.samples, self.calls)[0]["passed"])

    def test_wrong_count(self):
        self.calls[1]["result"]["completed"] = 2
        with self.assertRaisesRegex(ValueError, "step reply"):
            step_windows(self.master, self.samples, self.calls)

    def test_skipped_stop(self):
        self.samples[3]["game"] = 4
        with self.assertRaisesRegex(ValueError, "step sample"):
            step_windows(self.master, self.samples, self.calls)

    def test_memory_drift_and_hidden_progress(self):
        samples = []
        for i, sample in enumerate(self.samples):
            frame = sample["frame"]
            samples.append(dict(sample, epoch=str(frame), main=str(frame),
                                phase=("boot", "menu", "scene")[i//6],
                                registers={"cpu.observed.ticks": frame*10, "thread.id": 1},
                                export=dict(serial=i+1, digest=frame)))
        check_ram.verify_steps(samples)
        samples[3]["main"] = "changed"
        with self.assertRaisesRegex(ValueError, "step drift"):
            check_ram.verify_steps(samples)
        samples[3]["main"] = str(samples[3]["frame"])
        samples[3]["epoch"] = "new"
        with self.assertRaisesRegex(ValueError, "step drift"):
            check_ram.verify_steps(samples)

    def test_change_latency(self):
        self.assertEqual(first_change(self.master, 1_900_000_000, 3_000_000_000, {0}), 100_040_000)
        self.assertIsNone(first_change(self.master, 1_900_000_000, 2_000_000_000, {0}))


class Camera(unittest.TestCase):
    def test_rgb_duplicates_and_partial_frame(self):
        pixels = [b"abc", b"abc", b"def", b"abc", b"xyz"]
        self.assertEqual(continuous.hash_rgb(io.BytesIO(b"".join(pixels)), 3),
                         [hashlib.sha256(p).hexdigest() for p in pixels])
        with self.assertRaisesRegex(ValueError, "partial RGB"):
            continuous.hash_rgb(io.BytesIO(b"xyzab"), 3)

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
