"""Reject missing or extra changes and unstable guest pictures in the final excerpt."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"pause"))
from frame_checks import pictures, timing


class TestCaptureRule(unittest.TestCase):
    def test_unbounded_warmup_in_json(self):
        tools = HERE.parents[3]/"docs/codex/platform-resume/ps2-pause-20261214/producer"
        if not (HERE/"capture_rule.py").exists():
            sys.path.insert(0,str(tools))
        import capture_rule
        policy = json.loads((HERE/"policy-frames.json").read_bytes())
        self.assertEqual(hashlib.sha256(Path(capture_rule.__file__).read_bytes()).hexdigest(),
                         policy["pins"]["captureRuleSha256"])
        def journal(branch):
            methods = ("bootstrap","launch_plan","launch","status","step","stop")
            return [dict(i=i,name=name,start_ns=branch*10**9+i*10**7,end_ns=branch*10**9+i*10**7+1,
                         failed=False) for i,name in enumerate(methods,1)]
        calls = {str(i):journal(i) for i in range(4)}
        timestamps = [i*16_667_000 for i in range(240)]
        video = dict(origin=0,grabs=timestamps,packets=timestamps,
                     progress="frame=240\ndup_frames=0\ndrop_frames=0\nprogress=end\n")
        result = json.loads(json.dumps(timing(video,calls),allow_nan=False))
        self.assertTrue(result["passed"])
        self.assertEqual(result["allowanceStretchesS"][0][0],"-Infinity")
        # The last branch has no further launch allowance after its steady point.
        timestamps[210] += 8_333_000
        with self.assertRaises(ValueError):
            timing(video,calls)


class TestVisual(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.video = dict(grabs=[round(i*1e9/60) for i in range(1000)],
                          origin=0,rgb=[min(i,120) for i in range(1000)])
        self.marks = [{"end":2_000_000_000},{"start":16_000_000_000}]
        def step(n,start,end):
            self.rows.append(dict(name="step",args={"count":n},failed=False,start_ns=round(start*1e9),
                                  end_ns=round(end*1e9)))
        step(600,0,2)
        for i in range(13):
            step(30 if i==12 else 1,3+i*.8,3.1+i*.8)
            for position in range(183+i*48,1000):
                self.video["rgb"][position]+=1

    def read(self):
        return pictures(self.video,self.rows,self.marks)

    def test_steps(self):
        self.assertEqual(self.read()["changes"],[1]*13)

    def test_drift(self):
        for position in (181,211):
            self.video["rgb"][position]+=100
            with self.assertRaises(ValueError):
                self.read()
            self.video["rgb"][position]-=100

    def test_missing_step(self):
        self.rows.pop(1)
        with self.assertRaises(ValueError):
            self.read()

    def test_static_motion(self):
        self.video["rgb"][:120] = [0]*120
        with self.assertRaises(ValueError):
            self.read()


if __name__=="__main__":
    unittest.main()
