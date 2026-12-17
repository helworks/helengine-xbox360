"""Negative controls for the replay evidence comparison."""
import unittest
from unittest.mock import patch

from review import compare, read_hud, verify
from timeline import ORIGINAL, fork


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.a = {360: {'image': 'a', 'cpu': 'A'}, 364: {'image':'b', 'cpu':'B'},
                  368: {'image':'c', 'cpu':'C'}, 376: {'image':'d', 'cpu':'D'}}

    def test_registers_and_image_both_required(self):
        compare(self.a, self.a)
        compare(self.a, {f: self.a[f] for f in (360, 364)})
        for key in ('cpu', 'image'):
            other = {f: dict(v) for f,v in self.a.items()}
            other[364][key] = 'mismatch'
            with self.assertRaises(ValueError):
                compare(self.a, other)

    def test_branch_requires_shared_prefix_and_different_raster(self):
        with self.assertRaises(ValueError):
            compare(self.a, self.a, 364)
        other = {f: dict(v) for f,v in self.a.items()}
        other[376]['image'] = 'new'
        compare(self.a, other, 364)
        other[364]['cpu'] = 'drift'
        with self.assertRaises(ValueError):
            compare(self.a, other, 364)

    def test_hud_observations_and_cpu_required(self):
        bank = {f'cpu.r{i}':0 for i in range(32)}
        bank.update({'thread.id':7, 'cpu.lr':0, 'cpu.ctr':0})
        row = dict(frame=363,tick=135,hits=136,thread=7,valid=1,li=0x38800003,
                   shift=0x56bc083c,gain=3,product=405,result=406)
        for field, raw in [('label',b'REV 1  GAIN 3'),('value',b'RESULT 406')]:
            row[field] = len(raw)
            for i in range(0,len(raw),8):
                row[f'{field}.{i}'] = int.from_bytes(raw[i:i+8],'little')
        bank.update({'cpu.code.'+k:v for k,v in row.items()})
        self.assertEqual(read_hud(bank,364)['value'], 'RESULT 406')
        for key in ('tick','hits','li','thread','result','value.8','label.0'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                read_hud({**bank,'cpu.code.'+key:0},364)
        del bank['cpu.r31']
        with self.assertRaises(ValueError):
            read_hud(bank,364)

    @patch('review.inspect', side_effect=lambda row: row)
    def test_branch_can_rejoin_after_an_earlier_raster_difference(self, _):
        base = dict(launch='first', samples=self.a, plan=dict(script=ORIGINAL, stop=376))
        branch = dict(launch='second', samples=dict(self.a),
                      plan=dict(script=fork(ORIGINAL,364,['left']), stop=376))
        branch['samples'][368] = dict(self.a[368],image='other')
        branch['samples'][371] = base['samples'][371] = dict(image='same', cpu='same')
        self.assertEqual(verify([base,branch])['checks'], ['branch'])
        branch['launch'] = 'first'
        with self.assertRaises(ValueError):
            verify([base,branch])


if __name__ == '__main__':
    unittest.main()
