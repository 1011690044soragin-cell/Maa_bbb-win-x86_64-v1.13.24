"""Windows resource + native keyboard-action regression, no Win32 device required."""

import ast
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import jsonc
import numpy as np
from PIL import Image

from maa.controller import CustomController
from maa.resource import Resource
from maa.tasker import LoggingLevelEnum, Tasker

from agent.custom.action.DesktopSuperstringQte import (
    CALIBRATION_PREFIX, KEY_NODES, NORMAL_KEYS, STOCK, DesktopSuperstringQte,
)
from agent.custom.utils.SuperstringQte import Cue, QteConfig


ROOT = Path(__file__).resolve().parents[1]
RESOURCE = ROOT / "resource" if (ROOT / "resource").is_dir() else ROOT / "assets/resource"
TASK_ROOT = ROOT / "tasks" if (ROOT / "tasks").is_dir() else ROOT / "assets/tasks"
PC_ENTRY = "超弦空间-PC-QTE-战中"
TASK = "超弦空间-已进入战斗"
OPTION = "超限空间战斗逻辑"
NEW_CASE = "PC QTE 自动切人（需标定）"
CASE_CONFIG = jsonc.loads((TASK_ROOT / "周期性/超弦空间.json").read_text(encoding="utf-8"))
Tasker.set_stdout_level(LoggingLevelEnum.Off)


def calibration(ready_frames=2):
    return QteConfig.parse({"enabled": True, "frame_size": [1280, 720],
                            "ready_frames": ready_frames, "clear_frames": 2, "confirm_timeout_ms": 500,
                            "slots": {
                                str(i): {kind: f"{CALIBRATION_PREFIX}{i}-{kind}" for kind in ("ready", "clear")}
                                for i in (1, 2)
                            }})


class MockCallbackTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.now = 100.0
        self.ready = (Cue.CLEAR, Cue.CLEAR)
        self.hud = True
        self.action = DesktopSuperstringQte()
        self.context = Mock()
        self.context.tasker.stopping = False
        self.context.get_node_data.side_effect = self.node
        self.context.run_recognition.side_effect = self.recognize
        self.context.run_action.return_value = SimpleNamespace(success=True)
        self.argv = SimpleNamespace(task_detail=SimpleNamespace(task_id=1))
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.image_root = Path(workspace.name)
        self.action._image_root = lambda: self.image_root
        self.config = calibration()
        for i in (1, 2):
            for kind in ("ready", "clear"):
                Image.new("RGB", (1, 1)).save(self.image_root / f"{CALIBRATION_PREFIX}{i}-{kind}.png")

    @staticmethod
    def node(name):
        if name == STOCK:
            return {"action": {"type": "ClickKey", "param": {"key": list(NORMAL_KEYS)}}}
        for node, keys in KEY_NODES.values():
            if name == node:
                return {"action": {"type": "ClickKey", "param": {"key": list(keys)}}}
        return {"recognition": {"type": "TemplateMatch",
                               "param": {"roi": [1120, 108, 30, 30], "template": [name + ".png"]}}}

    def recognize(self, name, image):
        self.assertIs(image, self.frame)
        if name == STOCK:
            return SimpleNamespace(hit=self.hud)
        label = name.removeprefix(CALIBRATION_PREFIX)
        cue = self.ready[int(label[0]) - 1]
        if cue is Cue.UNKNOWN:
            return None
        return SimpleNamespace(hit=(cue is Cue.READY) == label.endswith("ready"))

    def tick(self, elapsed_ms=100, processing_ms=0):
        self.now += elapsed_ms / 1000
        before = self.context.run_action.call_count
        self.context.tasker.controller.post_screencap.return_value.wait.return_value.get.return_value = self.frame
        stamp = self.now
        clock = Mock(side_effect=lambda: stamp if clock.call_count == 1 else stamp + processing_ms / 1000)
        with patch("agent.custom.action.DesktopSuperstringQte.time.monotonic", clock), patch.object(
                self.action, "_load", return_value=self.config):
            result = self.action.run(self.context, self.argv)
        actions = [call.args[0] for call in self.context.run_action.call_args_list[before:]]
        self.assertLessEqual(len(actions), 1)
        self.context.tasker.controller.post_click.assert_not_called()
        self.context.run_task.assert_not_called()
        return result, actions

    def test_disabled_profile_only_runs_one_stock_action(self):
        self.assertIsNone(DesktopSuperstringQte._load())
        self.config = None
        self.ready = (Cue.READY, Cue.READY)
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual([call.args[0] for call in self.context.run_recognition.call_args_list], [STOCK])

    def test_disabled_default_without_hud_or_when_stopping_sends_no_keys(self):
        self.config = None
        self.hud = False
        self.assertEqual(self.tick(), (True, []))
        self.hud = True
        self.context.tasker.stopping = True
        self.assertEqual(self.tick(), (False, []))

    def test_stale_frame_blocks_stock_and_switch(self):
        for _ in range(2):
            self.ready = (Cue.READY, Cue.READY)
            self.assertEqual(self.tick(processing_ms=800), (True, []))
        self.config = None
        self.assertEqual(self.tick(processing_ms=800), (True, []))

    def test_variant_frame_never_uses_other_geometry_for_switch(self):
        self.frame = np.zeros((900, 1600, 3), dtype=np.uint8)
        self.ready = (Cue.READY, Cue.READY)
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [STOCK]))

    def test_slot_2_only_waits_then_resumes_stock_on_timeout(self):
        self.ready = (Cue.CLEAR, Cue.READY)
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [KEY_NODES[2][0]]))
        self.assertEqual(self.tick(elapsed_ms=300), (True, []))
        self.assertEqual(self.tick(elapsed_ms=250), (True, [STOCK]))
        self.assertEqual(self.action.states[1]["qte"].outcome, "timeout_unconfirmed")
        self.assertEqual(self.tick(), (True, [STOCK]))

    def test_pipeline_gap_resets_partial_readiness_and_keeps_consumed_lock(self):
        self.ready = (Cue.READY, Cue.CLEAR)
        self.assertEqual(self.tick(), (True, [STOCK]))
        # The outer HUD node skipped us long enough that frames don't form a streak.
        self.assertEqual(self.tick(elapsed_ms=750), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [KEY_NODES[1][0]]))
        self.assertEqual(self.tick(elapsed_ms=750), (True, [STOCK]))
        self.assertEqual(self.action.states[1]["qte"].outcome, "observation_lost_unconfirmed")
        self.assertEqual(self.tick(), (True, [STOCK]))

    def test_double_priority_and_reordering_require_clear_in_each_slot(self):
        self.ready = (Cue.READY, Cue.READY)
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [KEY_NODES[1][0]]))
        self.ready = (Cue.CLEAR, Cue.READY)
        self.assertEqual(self.tick(), (True, []))
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.tick(elapsed_ms=400), (True, [STOCK]))
        self.ready = (Cue.CLEAR, Cue.CLEAR)
        self.tick()
        self.tick()
        self.ready = (Cue.CLEAR, Cue.READY)
        self.tick()
        self.assertEqual(self.tick(), (True, [KEY_NODES[2][0]]))

    def test_hud_dropout_or_failed_screencap_cannot_replay_slot_1(self):
        self.ready = (Cue.READY, Cue.CLEAR)
        self.tick()
        self.assertEqual(self.tick(), (True, [KEY_NODES[1][0]]))
        self.hud = False
        self.assertEqual(self.tick(), (True, []))
        self.hud = True
        frame, self.frame = self.frame, None
        self.assertEqual(self.tick(), (False, []))
        self.frame = frame
        self.assertEqual(self.tick(elapsed_ms=600), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [STOCK]))

    def test_click_or_wrong_key_action_is_not_used(self):
        def overrides(name):
            if name == KEY_NODES[1][0]:
                return {"action": {"type": "Click", "param": {"target": [1208, 147]}}}
            return self.node(name)

        self.context.get_node_data.side_effect = overrides
        self.ready = (Cue.READY, Cue.CLEAR)
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.tick(), (True, [STOCK]))
        self.assertEqual(self.action.states[1]["qte"].outcome, "invalid_key_node")

        self.config = None
        self.context.get_node_data.side_effect = lambda name: {"action": {"type": "ClickKey", "param": {"key": [49, 50]}}}
        self.assertEqual(self.tick(), (False, []))

    def test_stop_mid_observation_suppresses_output(self):
        self.ready = (Cue.READY, Cue.CLEAR)
        self.tick()

        def interrupted(name, image):
            if name.startswith(CALIBRATION_PREFIX):
                self.context.tasker.stopping = True
            return self.recognize(name, image)

        self.context.run_recognition.side_effect = interrupted
        self.assertEqual(self.tick(), (False, []))

    def test_snapshot_missing_pc_assets_keeps_stock(self):
        with tempfile.TemporaryDirectory() as blank:
            self.action._image_root = lambda: Path(blank)
            self.ready = (Cue.READY, Cue.READY)
            self.assertEqual(self.tick(), (True, [STOCK]))
            self.assertTrue(all(call.args[0] == STOCK for call in self.context.run_recognition.call_args_list))

    def test_failed_submit_then_next_callback_normal_no_repeat(self):
        self.ready = (Cue.READY, Cue.CLEAR)
        self.tick()
        self.context.run_action.return_value = SimpleNamespace(success=False)
        self.assertEqual(self.tick(), (True, [KEY_NODES[1][0]]))
        self.assertEqual(self.action.states[1]["qte"].outcome, "controller_failed")
        self.context.run_action.return_value = SimpleNamespace(success=True)
        self.assertEqual(self.tick(elapsed_ms=800), (True, [STOCK]))


class NativeTests(unittest.TestCase):
    def _resource(self, *extra):
        resource = Resource()
        for bundle in ("base", *extra):
            self.assertTrue(resource.post_bundle(RESOURCE / bundle).wait().succeeded)
        return resource

    def test_only_desktop_overlay_exposes_pc_nodes_and_legacy_options_are_unchanged(self):
        cases = CASE_CONFIG["option"][OPTION]["cases"]
        self.assertEqual(CASE_CONFIG["task"][0]["controller"], ["桌面端"])
        self.assertEqual(CASE_CONFIG["option"][OPTION]["default_case"], "切人的通用战斗逻辑")
        base = self._resource()
        self.assertIsNone(base.get_node_data(PC_ENTRY))
        base_next = base.get_node_data(TASK)["next"]
        for overlays in (("resource_win32",), ("resource_win32", "resource_win32_jp"),
                         ("resource_win32", "resource_tw"), ("resource_win32", "resource_win32_jp", "resource_tw")):
            with self.subTest(overlays=overlays):
                resource = self._resource(*overlays)
                self.assertEqual(resource.get_node_data(PC_ENTRY)["action"]["param"]["custom_action"],
                                 "DesktopSuperstringQte")
                self.assertEqual(resource.get_node_data(STOCK)["action"]["param"]["key"], list(NORMAL_KEYS))
                self.assertTrue(all(DesktopSuperstringQte._keys_match(resource, *args) for args in KEY_NODES.values()))
                for case, want in zip(cases, ("超限空间战斗-切人-乱打战斗逻辑-战中", STOCK)):
                    self.assertTrue(resource.override_pipeline(case["pipeline_override"]))
                    self.assertEqual(resource.get_node_data(TASK)["next"][0]["name"], want)
                self.assertEqual(cases[2]["name"], NEW_CASE)
                self.assertTrue(resource.override_pipeline(cases[2]["pipeline_override"]))
                expected = [dict(item) for item in base_next]
                expected[1]["name"] = PC_ENTRY
                self.assertEqual(resource.get_node_data(TASK)["next"], expected)
        source = ast.parse((ROOT / "agent/CustomFile.py").read_text(encoding="utf-8"))
        registration = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == "DesktopSuperstringQte_Cls")
        self.assertIn("DesktopSuperstringQte", ast.unparse(registration.decorator_list[0]))

    def test_real_win32_resource_actions_via_memory_only_keyboard(self):
        for triggered, expected in ((None, NORMAL_KEYS), (1, (49,)), (2, (50,))):
            with self.subTest(triggered=triggered), tempfile.TemporaryDirectory() as directory:
                resource = self._resource("resource_win32")
                root = Path(directory)
                (root / "image").mkdir()
                (root / "pipeline").mkdir()
                frame = np.zeros((720, 1280, 3), dtype=np.uint8)
                keyboard = []
                rng = np.random.default_rng(91)
                pipe = {}
                hud = "pc-synthetic-hud.png"
                slots = [(hud, 30, 61, True)]
                slots.extend((f"{CALIBRATION_PREFIX}{i}-{kind}", 1160, y,
                              (triggered == i) == (kind == "ready"))
                             for i, y in ((1, 140), (2, 270)) for kind in ("ready", "clear"))
                for name, x, y, show in slots:
                    pixels = rng.integers(10, 245, size=(16, 16, 3), dtype=np.uint8)
                    filename = name if name.endswith(".png") else name + ".png"
                    Image.fromarray(pixels).save(root / "image" / filename)
                    if show:
                        frame[y:y+16, x:x+16] = pixels
                    if name != hud:
                        pipe[name] = {"recognition": {"type": "TemplateMatch", "param": {
                            "roi": [x-2, y-2, 21, 21], "threshold": [0.99], "template": [filename],
                        }}}
                (root / "pipeline/synthetic.json").write_text(jsonc.dumps(pipe, ensure_ascii=False), encoding="utf-8")
                self.assertTrue(resource.post_bundle(root).wait().succeeded)
                self.assertTrue(resource.override_pipeline(CASE_CONFIG["option"][OPTION]["cases"][2]["pipeline_override"]))

                class Probe(DesktopSuperstringQte):
                    @staticmethod
                    def _image_root():
                        return root / "image"

                    @staticmethod
                    def _load():
                        return None if triggered is None else calibration(ready_frames=1)

                class LocalKeys(CustomController):
                    def connect(self):
                        return True

                    def request_uuid(self):
                        return "pc-qte-memory-only-keys"

                    def screencap(self):
                        return frame[:, :, ::-1].copy()

                    def get_features(self):
                        return 0

                    def click_key(self, keycode):
                        keyboard.append(keycode)
                        return True

                controller, tasker, probe = LocalKeys(), Tasker(), Probe()
                self.assertTrue(resource.register_custom_action("DesktopSuperstringQte", probe))
                self.assertTrue(controller.post_connection().wait().succeeded)
                self.assertTrue(tasker.bind(resource, controller))
                replacement = {"recognition": {"type": "TemplateMatch", "param": {
                    "roi": [28, 59, 21, 21], "template": [hud], "threshold": [0.99], "green_mask": False}}}
                # Use the real selected PC node/action; only substitute images and
                # end the fixture after one callback. Do not follow stock node's loop.
                override = {STOCK: replacement, PC_ENTRY: {**replacement, "next": []}}
                self.assertTrue(tasker.post_task(PC_ENTRY, override).wait().succeeded)
                self.assertEqual(tuple(keyboard), expected)


if __name__ == "__main__":
    unittest.main()
