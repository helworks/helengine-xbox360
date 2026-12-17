"""Offline timeline controls. No emulator, network, scratch files or title needed."""
import unittest

import timeline as t


class TimelineTests(unittest.TestCase):
    def test_seek_preserves_held_button(self):
        self.assertEqual(t.segments(t.ORIGINAL, 364), [(364, ['up'])])
        self.assertEqual(t.segments(t.ORIGINAL, 360), [])
        self.assertEqual(t.segments(t.ORIGINAL, 370)[-1], (370, []))

    def test_branch_inside_input_starts_after_checkpoint(self):
        fork = t.fork(t.ORIGINAL, 364, ['left'])
        self.assertEqual(t.segments(t.ORIGINAL, 364), t.segments(fork, 364))
        self.assertEqual(t.segments(fork, 365)[-1], (365, ['left']))
        self.assertEqual(t.segments(t.ORIGINAL, 365)[-1], (365, ['up']))
        self.assertEqual(t.segments(t.ORIGINAL, 376)[-2:], t.segments(fork, 376)[-2:])

    def test_invalid_script_rejected(self):
        for edit in ([], [[0, []]], [[False, []]], [[1, ['up','up']]], [[5001, []]],
                     [[1, ['invalid']]], [[3, ['a'], 'extra']]):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                t.segments(edit, 360)
        for frame in (359, 377, 360.0, True):
            with self.assertRaises(ValueError):
                t.segments(t.ORIGINAL, frame)

    def test_cannot_fork_at_an_edge_or_into_same_state(self):
        for frame, buttons in [(360, []), (368, []), (364, ['up'])]:
            with self.assertRaises(ValueError):
                t.fork(t.ORIGINAL, frame, buttons)
        with self.assertRaises(ValueError):
            t.fork([[8, ['a','up']]],364,['up','a'])


if __name__ == '__main__':
    unittest.main()
