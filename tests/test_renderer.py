"""Run with python -m unittest discover -s tests."""
import importlib.util
import pathlib
import unittest
from datetime import datetime, timedelta, timezone

path = pathlib.Path(__file__).parents[1] / "custom_components/twinkly_ai/renderer.py"
spec = importlib.util.spec_from_file_location("renderer", path)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

class RendererTest(unittest.TestCase):
    def scene(self, pattern):
        return {"id":"5019efc2-2484-4a2d-b1ab-40df59653986","name":"Test","pattern":pattern,
            "palette":[[255,0,0,0],[0,0,0,255]],"brightness":0.3,"cycles":1,
            "expires_at":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
    def test_patterns(self):
        for pattern in r.PATTERNS:
            s = self.scene(pattern)
            self.assertEqual(r.validate(s), s)
            data = r.render(s,{},600)
            self.assertEqual(len(data),600*48*4)
            self.assertLessEqual(max(data),90)
            self.assertTrue(any(data))
    def test_validation(self):
        s=self.scene("wave")
        s["brightness"]=1
        with self.assertRaises(ValueError):
            r.validate(s)
    def test_layout(self):
        self.assertEqual(r.positions({"coordinates":[{"x":0,"y":0},{"x":2,"y":3}]},2),[(0,0,0.5),(1,1,0.5)])
    def test_wire_order(self):
        s=self.scene("wave")
        s["palette"]=[[255,0,0,0],[255,0,0,0]]
        self.assertEqual(r.render(s,{},1)[:4],bytes([0,76,0,0]))
