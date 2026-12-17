"""Exercise exact-count controls, replay equivalence and rejection semantics without a display."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"pause"))
from frame_route import BRANCHES, INVALID, route


def simulate(branch, mutation=None):
    samples = []
    frame, state, mask = 0, "frozen", 0
    user = dict(launch_id="launch",emulator_pid=10)
    def call(name,args,reject=False):
        nonlocal frame, state, mask
        if reject:
            n = args["count"]
            return dict(error=dict(code="not_frozen" if n==1 else "bad_params",
                                   message=INVALID.get(n,"running") if mutation!="failure" else "unknown"))
        if name == "status":
            if state=="running":
                frame += 5
            return dict(frame=frame,state=state,runtime_instance=user,emulator_identity=user,
                        adapter="xenia",connected=True,capability_revision="r",
                        input_override=dict(pressed_mask=mask))
        if name == "step":
            n = args["count"]
            frame += n
            return dict(frame=frame,state=state,count=n,requested=n,completed=n+(mutation=="count"),
                        frame_before=frame-n,unit="frames",was_running=False,status="completed")
        if name == "debug":
            buttons = args["arguments"]["buttons"]
            mask = sum({"up":16,"down":32,"a":1}[b] for b in buttons)
            return dict(applied_buttons=buttons,applied_mask=hex(mask+(mutation=="input")))
        state = {"resume":"running","pause":"frozen"}[name]
        return dict(frame=frame,state=state,status="completed")
    route(branch,call,lambda p,n:samples.append(n),lambda _:None,dict(launch="launch",pid=10))
    return samples


class TestFrames(unittest.TestCase):
    def test_routes(self):
        for b,n in zip(BRANCHES,(2,2,2,43)):
            samples = simulate(b)
            self.assertEqual(len(samples),n)
            self.assertEqual(samples[:2],[1,11])
        for n in (12,126,601):
            self.assertEqual(samples.count(n),3)
        self.assertEqual(samples.count(1273),5)

    def test_negative(self):
        for fault in ("count","input","failure"):
            with self.subTest(fault=fault),self.assertRaises(ValueError):
                simulate("A2",fault)


if __name__=="__main__":
    unittest.main()
