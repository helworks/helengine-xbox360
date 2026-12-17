"""Checks for the additional requirements of the private Pause qualification."""
import hashlib
import json
import unittest

import qualify


class Qualification(unittest.TestCase):
    def test_policy(self):
        policy = qualify.HERE/"policy-v1.json"
        self.assertEqual(qualify.PIN, qualify.continuous.digest(policy))
        doc = json.loads(policy.read_bytes())
        self.assertEqual(52, len(set(doc["requiredChecks"])))
        self.assertEqual(doc["pins"]["buildSha256"], qualify.check_ram.BUILDS[doc["pins"]["emulatorSha256"]])

    def test_code_counter_and_pc(self):
        code = b"12345678"
        policy = dict(limits=dict(registers=1, codeBytes=len(code)),
                      pins=dict(codeSha256=hashlib.sha256(code).hexdigest()))
        rows, samples = [], []
        for frame in range(1,25):
            samples.append(dict(game=frame, frame=frame, phase="boot", code=policy["pins"]["codeSha256"],
                                registers={"thread.id":1}))
            for address, value in ((qualify.BASE,code[:4]),(qualify.BASE+4,code[4:]),
                                   (qualify.COUNTER,frame.to_bytes(4,"big"))):
                rows.append(dict(name="read_memory",args=dict(address=address,length=len(value),memory_type="vm"),
                                 result=dict(frame=frame,hex=value.hex(),execution_state="frozen")))
            rows.append(dict(name="get_state",result=dict(frame=frame,state={"cpu.export.serial":frame})))
        self.assertEqual(len(qualify.vm(rows,samples,policy)),24)
        for index, obj, key, value in ((0,"args","length",3),(1,"args","address",qualify.BASE+3),
                                      (1,"result","hex","00112233"),(2,"result","hex","000000ff"),
                                      (3,"result","frame",7)):
            with self.subTest(index=index,key=key):
                original = rows[index][obj][key]
                rows[index][obj][key] = value
                with self.assertRaises((ValueError,RuntimeError)):
                    qualify.vm(rows,samples,policy)
                rows[index][obj][key] = original

    def test_atomic_tap_insufficient(self):
        with self.assertRaises((ValueError,RuntimeError)):
            qualify.navigation([dict(name="tap",failed=False)],[])


if __name__ == "__main__":
    unittest.main()
