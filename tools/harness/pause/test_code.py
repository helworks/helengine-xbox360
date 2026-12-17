import unittest

from code_checks import confirm, unpack, check_route


class Code(unittest.TestCase):
    def test_route(self):
        expected = [("step", {"count": 60}),
                    ("tap", dict(buttons=["a"], press_frames=12, after_frames=120)),
                    ("tap", dict(buttons=["a"], press_frames=12, after_frames=18)),
                    ("step", {"count": 138}), ("step", {"count": 1})]
        check_route(expected)
        with self.assertRaisesRegex(ValueError, "menu route"):
            check_route(expected[:-1])
        expected[1][1]["buttons"] = ["b"]
        with self.assertRaisesRegex(ValueError, "menu route"):
            check_route(expected)

    def test_hud_strings(self):
        raw = b"REV 1  GAIN 5"
        row = {"label": len(raw), "label.0": int.from_bytes(raw[:8], "little"),
               "label.8": int.from_bytes(raw[8:], "little")}
        self.assertEqual(unpack(row, "label"), raw.decode())

    def test_observer(self):
        row = dict(valid=1, hits=6, frame=359, thread=7, li=0x38800005, shift=0x56bc103a,
                   gain=5, tick=11, product=55, result=56, label="REV 1  GAIN 5", value="RESULT 56")
        confirm(row, 5, 360, 7)
        for field, value in (("shift",0x56bc083c), ("tick",10), ("label","REV 1 GAIN 3"),
                             ("value","RESULT 55"), ("frame",360), ("product",54)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                confirm(dict(row, **{field: value}), 5, 360, 7)


if __name__ == "__main__":
    unittest.main()
