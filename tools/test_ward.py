"""隔离验证病区可达性、持续观察和可逆实验。"""
import math
import unittest
from unittest.mock import patch

from server import scene, ward


class WardTest(unittest.TestCase):
    def setUp(self):
        self.site = scene.Scene("ward")
        self.room = self.site.ward
        self.s = self.site.objects
        self.clock = self.enterContext(patch.object(ward, "time"))
        self.now = 50

    def move(self, pose, delta=.25):
        self.now += delta
        self.clock.monotonic.return_value = self.now
        return self.room.move("p", pose, self.s)

    def face(self, key, x, z, *, low=False, torch=True, count=4):
        _, tx, ty, tz, *_ = ward.layout(self.s)["targets"][key]
        self.assertTrue(ward.clear(x, z, ward.layout(self.s)["blocks"]))
        pose = dict(x=x, z=z, yaw=math.atan2(x-tx, z-tz), low=low, torch=torch,
                    pitch=math.atan2(ty-(.69 if low else 1.61), math.hypot(x-tx, z-tz)))
        self.room.visitors["p"] = ward.Visitor(pose)
        for _ in range(count):
            self.assertIn("pose", self.move(pose))
        return pose

    def act(self, key):
        self.site.act("甲", dict(revision=self.site.revision, action=key), "p")

    def test_door_walk_and_speed(self):
        with self.assertRaises(ValueError):
            self.move(dict(ward.START, x=float("nan")))
        self.assertIn("correction", self.move(dict(ward.START, z=1)))
        for z in [9, 8, 7, 6, 5, 4, 3.5]:
            self.assertIn("pose", self.move(dict(ward.START, z=z), .4))
        self.assertIn("correction", self.move(dict(ward.START, z=2.5), .4))
        self.act("door")
        self.assertIn("pose", self.move(dict(ward.START, z=3, yaw=math.pi/2, pitch=-.34)))
        with self.assertRaisesRegex(ValueError, "门口"):
            self.act("door")
        self.assertFalse(self.site.found)

    def test_no_blind_clicks_or_stale_focus(self):
        self.move(ward.START)
        for key in [*ward.TARGETS, "reverse"]:
            with self.assertRaises(ValueError):
                self.act(key)
        self.face("sheet", -1.95, -.85, torch=False)
        with self.assertRaises(ValueError):
            self.act("sheet")
        p = self.face("sheet", -1.95, -.85, count=1)
        with self.assertRaises(ValueError):
            self.act("sheet")
        self.move(p, 2)
        with self.assertRaises(ValueError):
            self.act("sheet")
        self.face("wrap", 1.95, -.6)
        with self.assertRaises(ValueError):
            self.act("wrap")
        self.assertFalse(self.site.found)

    def test_obstructions_and_reversible_experiments(self):
        def check(key, x, z, **kw):
            self.face(key, x, z, **kw)
            self.act(key)
        check("sheet", -1.95, -.85)
        check("curtain", .82, -1)
        check("lamp", 3, -2.5)
        check("sheet", -1.95, -.85)
        self.assertEqual(list(self.site.found), ["stain"])
        check("curtain", .82, -1)
        check("sheet", -1.95, -.85)
        self.assertIn("faded", self.site.found)
        check("curtain", .82, -3.1)
        check("glass", 0, 1.1)
        self.assertTrue(self.s["glass"])
        self.assertFalse(self.s["curtain"])
        self.site.found.clear()
        check("sheet", -1.95, -.85)
        check("glass", 0, 1.1)
        check("sheet", -1.95, -.85)
        self.assertEqual(list(self.site.found), ["faded", "stain"])
        ray = dict(ward.START, x=.8, z=-2, yaw=math.pi/2)
        obj = ("遮挡测试", -.8, 1.61, -2, .1, 2)
        self.assertFalse(ward.aimed(ray, obj, ward.layout(self.s)["blocks"]))
        self.assertTrue(ward.aimed(ray, obj, ward.layout(dict(self.s, curtain=2))["blocks"]))

    def test_shadow_needs_the_correct_side_and_backlight(self):
        for x, light in ((-.76, False), (.76, True)):
            self.face("pressure", x, -2.55, torch=light)
            with self.assertRaises(ValueError):
                self.act("pressure")
        self.face("pressure", .76, -2.55, torch=False)
        self.act("pressure")
        self.assertIn("pressure", self.site.found)
        for changed in [dict(lamp=False), dict(curtain=1), dict(glass=True)]:
            self.assertNotIn("pressure", ward.layout({**self.s, **changed})["targets"])

    def test_chart_and_other_evidence(self):
        self.face("chart", 0, 6)
        with self.assertRaises(ValueError):
            self.act("reverse")
        self.act("chart")
        self.act("reverse")
        for name, x, z in [("tube", -.7, -2), ("palm", -2.9, -2.75), ("wrap", 1.95, -.6)]:
            self.face(name, x, z, low=name == "wrap")
            self.act(name)
        self.assertEqual(list(self.site.found), ["chart", "reverse", "tube", "palm", "wrap"])
