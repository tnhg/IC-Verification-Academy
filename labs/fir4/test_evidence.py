"""Negative tests run entirely in memory. No RTL, cache or archive edits."""
import json
import unittest
from checks import validate, validate_full
from setup_tools import ROOT
from mapping import verify


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.normal, cls.fault, cls.full = [(ROOT/"logs"/p).read_text("utf8").strip().rsplit("\n",1)[0]
                                          for p in ("fir4.log", "fir4.fault.log", "full.log")]
        cls.rom = (ROOT/"logs/rom.json").read_bytes()

    def test_cycle_rejection(self):
        for name,src,dst in [
            ("normal","accepted=212","accepted=211"),
            ("normal","mismatches=0","mismatches=9"),
            ("normal","y=-1 exp_w=-1","y=0 exp_w=-1"),
            ("fault","AFTER tick=3 z1=16","AFTER tick=3 z1=-4"),
            ("fault","MISMATCH tick=7 pop=0","MISMATCH tick=7 pop=1"),
            ("fault","TRACE tick=8","TRACE tick=9"),
            ("fault","Time: 156000","Time: 160000"),
            ("fault","EXIT 1","EXIT 0")]:
            with self.subTest(src=src):
                data = getattr(self,name)
                self.assertIn(src,data)
                with self.assertRaises(ValueError):
                    validate(data.replace(src,dst,1),name == "fault")

    def test_full_rejection(self):
        for src,dst in [
            ("SAT proof finished","SAT timed out"),
            ("Induction step proven","Step attempted"),
            ("functional_bins=6/6","functional_bins=5/6"),
            ("warning: Some","warning: New"),
            ("watchdog_detected=1","watchdog_detected=0"),
            ("seed=9001","seed=42"),
            ("0,16384,67108864,2048","0,16384,67108864,2047"),
            ("GTKWave Analyzer","Unavailable")]:
            with self.subTest(src=src):
                self.assertIn(src,self.full)
                with self.assertRaises(ValueError):
                    validate_full(self.full.replace(src,dst,1),self.rom)

    def test_banks(self):
        for case in ("address","sample","parity","fanout"):
            obj = json.loads(self.rom)
            bank = obj["banks"]["rom.0.2"]
            if case == "address":
                bank["pins"]["ADDRARDADDR"][4] = "0"
            elif case == "fanout":
                obj["used"].append(bank["pins"]["DOBDO"][0])
            else:
                bits = bank["init" if case == "sample" else "parity"]
                bits[0] = str(1-int(bits[0][0])) + bits[0][1:]
            with self.subTest(case=case), self.assertRaises(ValueError):
                verify(obj)


if __name__ == "__main__":
    unittest.main()
