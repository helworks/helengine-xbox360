"""Run with py -3.11 -B tools/harness/iteration/test_xex.py."""
import unittest

import xex


class Iteration(unittest.TestCase):
    def test_code_payload_is_bound_to_real_entities(self):
        cooked = xex.gameplay.INPUTS / 'pair/A/staged-content/cooked/scenes'
        code = (cooked / 'diagnostics/harness-code.hasset').read_bytes()
        menu = (cooked / 'demodiscmainmenu.hasset').read_bytes()
        xex.check_scene(menu, code)
        with self.assertRaises(ValueError):
            xex.check_scene(menu.replace(b'harness-code', b'harness-play'), code)
        with self.assertRaises(ValueError):
            xex.check_scene(menu, code.replace(b'Marker', b'Broken'))

    def test_only_deserializer_and_gameplay_move(self):
        game = ['GeneratedRuntimeHarnessSceneComponentDeserializer.cpp',
                'HarnessSceneComponent.cpp', 'HarnessState.cpp']
        fixed = ['Core.cpp', 'runtime/native_string.cpp']
        manifest = '\n'.join(f'#include "{name}"' for name in fixed + game)
        self.assertEqual(xex.partition(manifest), (fixed, game))
        for invalid in (manifest + '\n#include "Core.cpp"', manifest + '\n#define OMIT 1',
                        manifest.rsplit('\n', 1)[0], manifest + '\n#include "../Other.cpp"'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                xex.partition(invalid)

    def test_xex_matches_the_elf_text(self):
        offset = 0x1000
        data = bytearray(offset * 2) + b'code'
        data[:4] = b'XEX2'
        data[8:12] = offset.to_bytes(4, 'big')
        xex.match_text(data, 0x82001000, b'code')
        for wrong in (b'CODE', b'code!', b''):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                xex.match_text(data, 0x82001000, wrong)

    def test_gain_only(self):
        a = b'initial\nCodeGain = 3U;\nfinal'
        b = b'initial\nCodeGain = 5U;\nfinal'
        xex.compare_header(a, b, 5)
        for wrong in (a, b + b'changed', b + b):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                xex.compare_header(a, wrong, 5)

    def test_powerpc_arithmetic(self):
        # li r4,3 / slwi r30,r24,1 / add r30,r30,r24 / addi r30,r30,1
        a = bytes.fromhex('38800003 571e083c 7fdec214 3bde0001')
        b = bytes.fromhex('38800005 571e103a 7fdec214 3bde0001')
        self.assertEqual(xex.native_gain(a), 3)
        self.assertEqual(xex.native_gain(b), 5)
        for bad in (a[:4] + b[4:], b[:4] + a[4:], a + a, a[:-4], b[:-1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                xex.native_gain(bad)

    def test_unrelated_edits_and_stale_executable_rejected(self):
        a = bytes.fromhex('38800003 571e083c 7fdec214 3bde0001')
        b = bytes.fromhex('38800005 571e103a 7fdec214 3bde0001')
        self.assertEqual(xex.compare_pair(b'head' + a, b'head' + b, 4, 20), [4, 8])
        for bad in (b'head' + a, b'hEad' + b, b'head' + b + b'!', b'head' + b[:-1] + b'!'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                xex.compare_pair(b'head' + a, bad, 4, 20)

    def test_nonidentical_return_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'xex did not reproduce'):
            xex.validate_repetition([{'elf': 'A', 'xex': 'A'}, {'elf': 'B', 'xex': 'B'},
                                     {'elf': 'A', 'xex': 'C'}])


if __name__ == '__main__':
    unittest.main()
