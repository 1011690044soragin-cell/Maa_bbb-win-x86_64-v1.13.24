"""Offline QTE tests: fake observations/clock plus native recognition on synthetic frames."""

import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from maa.controller import CustomController
from maa.resource import Resource
from maa.tasker import LoggingLevelEnum, Tasker

from agent.custom.action.SuperstringCombat import SuperstringCombat
from agent.custom.utils.SuperstringQte import Cue, QteConfig, observe, validate_nodes


Tasker.set_stdout_level(LoggingLevelEnum.Off)
ROOT = Path(__file__).resolve().parents[1]

QTE = {
    "enabled": True,
    "frame_size": [1280, 720],
    "slots": {
        "1": {"ready": "test-ready1", "clear": "test-clear1", "confirm": "test-confirm1"},
        "2": {"ready": "test-ready2", "clear": "test-clear2"},
    },
    "ready_frames": 2,
    "clear_frames": 2,
    "confirm_timeout_ms": 500,
    "cooldown_ms": 100,
}
SW1, SW2, ATTACK, WEAPON = (1208, 147), (1203, 285), (1173, 615), (1045, 512)


class CallbackTests(unittest.TestCase):
    def setUp(self):
        self.action = SuperstringCombat()
        self.controller = Mock()
        self.image = np.zeros((720, 1280, 3), np.uint8)
        self.argv = SimpleNamespace(custom_action_param={"role": "窈窕谍影", "variant": "standard", "team": "default"},
                                    task_detail=SimpleNamespace(task_id=1))
        self.role, self.team = self.action._load(self.argv.custom_action_param)
        self.team["qte"] = json.loads(json.dumps(QTE))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.image_root = Path(directory.name)
        for name in ("test-ready1", "test-clear1", "test-confirm1", "test-ready2", "test-clear2", "duplicate"):
            Image.new("RGB", (1, 1)).save(self.image_root / f"{name}.png")
        self.action._qte_image_root = lambda: self.image_root
        self.hud, self.now = True, 100.0
        self.cues = (Cue.CLEAR, Cue.CLEAR)
        self.confirm = False
        self.context = SimpleNamespace(
            tasker=SimpleNamespace(controller=self.controller, stopping=False),
            get_node_data=Mock(side_effect=self.node),
            run_recognition=Mock(side_effect=self.recognize),
        )
        self.controller.post_click.return_value.wait.return_value.succeeded = True

    @staticmethod
    def node(name):
        return {"recognition": {"type": "TemplateMatch",
                                "param": {"roi": [10, 10, 30, 30], "template": [name + ".png"]}}}

    def recognize(self, name, image):
        self.assertIs(image, self.image)
        if name in ("战斗逻辑-战斗中", "角色战斗-生命HUD"):
            return SimpleNamespace(hit=self.hud)
        if name.startswith("test-confirm"):
            return SimpleNamespace(hit=self.confirm)
        cue = self.cues[int(name[-1]) - 1]
        if cue is Cue.UNKNOWN:
            return None
        return SimpleNamespace(hit=(cue is Cue.READY) == name.startswith("test-ready"))

    def tick(self, ms=100, cues=None, elapsed_ms=None):
        self.now += ms / 1000
        if cues is not None:
            self.cues = cues
        self.controller.post_screencap.return_value.wait.return_value.get.return_value = self.image
        before = self.controller.post_click.call_count
        stamp = self.now
        clock = Mock(return_value=stamp) if elapsed_ms is None else Mock(side_effect=lambda: stamp if clock.call_count == 1 else stamp + elapsed_ms / 1000)
        with patch.object(self.action, "_load", return_value=(self.role, self.team)), patch(
                "agent.custom.action.SuperstringCombat.time.monotonic", clock):
            outcome = self.action.run(self.context, self.argv)
        clicks = [c.args for c in self.controller.post_click.call_args_list[before:]]
        self.assertLessEqual(len(clicks), 1)
        return outcome, clicks

    def switches(self):
        return [c.args for c in self.controller.post_click.call_args_list if c.args in (SW1, SW2)]

    def state(self):
        return self.action.states[self.argv.task_detail.task_id].get("qte_state")

    def test_disabled_and_no_signal_preserve_attack_cooldown(self):
        self.team["qte"]["enabled"] = False
        self.assertEqual(self.tick(), (True, [WEAPON]))
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertEqual(self.tick(), (True, []))
        self.assertFalse(self.context.get_node_data.called)
        self.team["qte"]["enabled"] = True
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertEqual(self.switches(), [])

    def test_slot_two_preempts_before_weapon_cooldown(self):
        self.assertEqual(self.tick(), (True, [WEAPON]))
        self.assertEqual(self.tick(cues=(Cue.CLEAR, Cue.READY)), (True, [ATTACK]))
        self.assertEqual(self.tick(), (True, [SW2]))
        self.assertLess(self.now - self.action.states[1]["last"]["weapon"], 1.2)

    def test_priority_and_two_slot_suppression_then_fresh_clear_rearm(self):
        self.tick(cues=(Cue.READY, Cue.READY))
        self.assertEqual(self.tick(), (True, [SW1]))
        self.assertEqual(self.tick(), (True, []))
        self.tick(ms=600)
        self.tick()
        self.assertEqual(self.switches(), [SW1])
        self.tick(cues=(Cue.CLEAR, Cue.CLEAR))
        self.tick()
        self.tick(cues=(Cue.CLEAR, Cue.READY))
        self.assertEqual(self.tick(), (True, [SW2]))

    def test_slot_reorder_requires_fresh_clear_even_if_slot_was_clear(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.tick(cues=(Cue.CLEAR, Cue.READY))
        self.tick()
        self.tick()
        self.assertEqual(self.switches(), [SW1])
        self.tick(cues=(Cue.CLEAR, Cue.CLEAR))
        self.tick()
        self.tick(cues=(Cue.CLEAR, Cue.READY))
        self.tick()
        self.assertEqual(self.switches(), [SW1, SW2])

    def test_exact_clear_threshold_at_completion_rearms_fresh_next_episode(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.assertEqual(self.tick(), (True, [SW1]))
        self.assertEqual(self.tick(cues=(Cue.CLEAR, Cue.CLEAR)), (True, []))
        self.assertNotIn(SW1, self.tick()[1])  # Finish only, no same-frame redispatch.
        self.assertEqual(self.state().outcome, "cue_cleared_unconfirmed")
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.assertEqual(self.tick(), (True, [SW1]))

    def test_other_ready_slot_remains_locked_at_confirmation_or_timeout(self):
        for confirmed in (True, False):
            with self.subTest(confirmed=confirmed):
                self.argv.task_detail.task_id += 1
                self.controller.post_click.reset_mock()
                self.confirm = False
                self.tick(cues=(Cue.READY, Cue.READY))
                self.assertEqual(self.tick(), (True, [SW1]))
                self.confirm = confirmed
                self.tick(ms=100 if confirmed else 600, cues=(Cue.CLEAR, Cue.READY))
                self.assertEqual(self.state().outcome,
                                 "visually_confirmed" if confirmed else "timeout_unconfirmed")
                self.tick(ms=600)
                self.tick()
                self.assertEqual(self.switches(), [SW1])

    def test_unknown_does_not_count_as_clear_or_keep_ready_streak(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick(cues=(Cue.UNKNOWN, Cue.CLEAR))
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.assertEqual(self.switches(), [])
        self.tick()
        self.tick(ms=600, cues=(Cue.UNKNOWN, Cue.UNKNOWN))
        self.tick()
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.assertEqual(self.switches(), [SW1])

    def test_affirmative_confirmation_vs_disappearance_and_timeout(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.confirm = True
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertEqual(self.state().outcome, "visually_confirmed")
        # A pre-existing marker isn't evidence that a click changed the screen.
        self.tick(cues=(Cue.CLEAR, Cue.CLEAR))
        self.tick()
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.assertEqual(self.tick(), (True, []))
        self.tick(cues=(Cue.CLEAR, Cue.CLEAR))
        self.tick()
        self.assertEqual(self.state().outcome, "cue_cleared_unconfirmed")
        self.assertEqual(self.switches(), [SW1, SW1])

    def test_click_failure_resumes_without_retry(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.controller.post_click.return_value.wait.return_value.succeeded = False
        self.assertEqual(self.tick(), (True, [SW1]))
        self.assertEqual(self.state().outcome, "controller_failed")
        self.controller.post_click.return_value.wait.return_value.succeeded = True
        self.tick(ms=200)
        self.tick()
        self.assertEqual(self.switches(), [SW1])
        self.assertTrue(any(c.args == ATTACK for c in self.controller.post_click.call_args_list))

    def test_timeout_resumes_ordinary_attack_and_logs_unconfirmed(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.assertEqual(self.tick(), (True, []))
        self.assertEqual(self.tick(ms=500), (True, [ATTACK]))
        self.assertEqual(self.state().outcome, "timeout_unconfirmed")
        self.tick(ms=500)
        self.assertEqual(self.switches(), [SW1])

    def test_hud_loss_stop_and_missing_frame_do_not_replay(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.hud = False
        self.assertEqual(self.tick(), (True, []))
        self.assertEqual(self.state().outcome, "observation_lost_unconfirmed")
        self.hud = True
        self.context.tasker.stopping = True
        self.assertEqual(self.tick(), (False, []))
        self.context.tasker.stopping = False
        previous_image = self.image
        self.image = None
        self.assertEqual(self.tick(), (False, []))
        self.image = previous_image
        self.tick()
        self.tick()
        self.assertEqual(self.switches(), [SW1])

    def test_stale_or_wrong_size_frames_do_not_switch(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR), elapsed_ms=600)
        self.tick(elapsed_ms=600)
        self.image = np.zeros((720, 1175, 3), np.uint8)
        self.tick()
        self.tick()
        self.assertEqual(self.switches(), [])

    def test_larger_16_by_9_geometry_does_not_reuse_1280_click_coordinates(self):
        self.team["qte"]["frame_size"] = [1920, 1080]
        self.image = np.zeros((1080, 1920, 3), np.uint8)
        self.assertEqual(self.tick(cues=(Cue.READY, Cue.READY)), (True, [WEAPON]))
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertFalse(self.context.get_node_data.called)

    def test_invalid_or_missing_config_or_node_leaves_legacy_path(self):
        self.team["qte"]["slots"]["1"]["ready"] = "test-clear1"
        self.assertEqual(self.tick(cues=(Cue.READY, Cue.CLEAR)), (True, [WEAPON]))
        self.assertFalse(self.context.get_node_data.called)
        self.team["qte"] = json.loads(json.dumps(QTE))
        self.context.get_node_data.return_value = None
        self.context.get_node_data.side_effect = None
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.tick()
        self.assertEqual(self.switches(), [])

    def test_slot_state_isolated_by_task_and_bounded(self):
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.tick()
        self.argv.task_detail.task_id = 2
        self.tick()
        self.tick()
        self.assertEqual(self.switches(), [SW1, SW1])
        for task_id in range(3, 70):
            self.argv.task_detail.task_id = task_id
            self.tick(cues=(Cue.CLEAR, Cue.CLEAR))
        self.assertEqual(len(self.action.states), 64)

    def test_rotation_has_priority_over_unverified_qte_in_combined_config(self):
        self.team["rotation"] = [{"switch": "switch_2", "role": "窈窕谍影", "cycle": ["attack"]}]
        self.assertEqual(self.tick(cues=(Cue.READY, Cue.READY)), (True, [SW2]))
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertFalse(self.context.get_node_data.called)

    def test_missing_task_id_disables_qte_without_breaking_legacy(self):
        self.argv.task_detail.task_id = None
        self.assertEqual(self.tick(cues=(Cue.READY, Cue.READY)), (True, [WEAPON]))
        self.assertEqual(self.tick(), (True, [ATTACK]))
        self.assertFalse(self.context.get_node_data.called)

    def test_ambiguous_positive_evidence_is_unknown(self):
        self.context.run_recognition.side_effect = lambda name, image: SimpleNamespace(hit=True)
        self.assertEqual(observe(self.context, QteConfig.parse(QTE), self.image), (Cue.UNKNOWN, Cue.UNKNOWN))

    def test_rejects_directhit_and_shared_template(self):
        self.context.get_node_data.side_effect = lambda name: {"recognition": {"type": "DirectHit", "param": {}}}
        with self.assertRaisesRegex(ValueError, "TemplateMatch"):
            validate_nodes(self.context, QteConfig.parse(QTE), self.image_root)
        self.context.get_node_data.side_effect = lambda name: self.node("duplicate")
        with self.assertRaisesRegex(ValueError, "复用了模板"):
            validate_nodes(self.context, QteConfig.parse(QTE), self.image_root)

    def test_missing_template_fails_closed(self):
        with tempfile.TemporaryDirectory() as empty:
            self.action._qte_image_root = lambda: Path(empty)
            self.assertEqual(self.tick(cues=(Cue.READY, Cue.READY)), (True, [WEAPON]))
            self.assertEqual(self.tick(), (True, [ATTACK]))
            self.assertEqual(self.switches(), [])
            self.assertFalse(any(str(c.args[0]).startswith("test-") for c in self.context.run_recognition.call_args_list))

    def test_invalid_role_switch_coordinate_never_falls_back(self):
        for bad in ([], [False, 147], [5000, 147], None):
            with self.subTest(bad=bad):
                self.argv.task_detail.task_id += 1
                self.role["touch_actions"]["switch_1"] = bad
                self.tick(cues=(Cue.READY, Cue.CLEAR))
                self.tick()
                self.assertEqual(self.state().outcome, "invalid_switch_coordinate")
        self.assertEqual(self.switches(), [])

    def test_missing_role_switch_key_keeps_documented_default_coordinate(self):
        del self.role["touch_actions"]["switch_1"]
        self.tick(cues=(Cue.READY, Cue.CLEAR))
        self.assertEqual(self.tick(), (True, [SW1]))

    def test_template_traversal_symlink_corrupt_and_oversized_rejected(self):
        config = QteConfig.parse(QTE)
        for bad in ("../slot1.png", r"..\slot1.png", "/absolute.png", r"C:slot1.png"):
            with self.subTest(bad=bad):
                self.context.get_node_data.side_effect = lambda name: self.node(bad[:-4])
                with self.assertRaisesRegex(ValueError, "相对于"):
                    validate_nodes(self.context, config, self.image_root)
        self.context.get_node_data.side_effect = self.node
        path = self.image_root / "test-ready1.png"
        path.write_text("not an image")
        with self.assertRaisesRegex(ValueError, "无法读取"):
            validate_nodes(self.context, config, self.image_root)
        Image.new("RGB", (31, 31)).save(path)
        with self.assertRaisesRegex(ValueError, "超过 ROI"):
            validate_nodes(self.context, config, self.image_root)
        with tempfile.TemporaryDirectory() as outside:
            external_image = Path(outside) / path.name
            Image.new("RGB", (1, 1)).save(external_image)
            path.unlink()
            try:
                path.symlink_to(external_image)
            except (OSError, NotImplementedError):
                self.skipTest("当前环境不能创建符号链接；其余路径校验已执行")
            with self.assertRaisesRegex(ValueError, "模板不在"):
                validate_nodes(self.context, config, self.image_root)


class NativeTests(unittest.TestCase):
    def test_packaged_layout_and_real_role_team_options_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            install = Path(directory)
            with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]), patch.object(
                    sys, "argv", ["install.py", "synthetic-test", "win", "x64"]):
                installer = runpy.run_path(str(ROOT / "tools/install.py"), run_name="qte_install_test")
            installer_globals = installer["install_resource"].__globals__
            installer_globals["install_path"] = install
            # Test the real copy/layout helpers, not OCR model downloads.
            installer_globals["configure_ocr_model"] = lambda: None
            installer["install_resource"]()
            installer["install_agent"]()
            base = install / "resource" / "base"
            task = json.loads((install / "tasks/周期性/超弦空间new.json").read_text(encoding="utf-8"))
            examples = ROOT / "docs/qte-calibration"
            team_example = json.loads((examples / "team-qte.json.example").read_text(encoding="utf-8"))
            self.assertIsNone(QteConfig.parse(team_example["qte"]))
            team_example["qte"]["enabled"] = True
            config = QteConfig.parse(team_example["qte"])
            pipeline_example = json.loads((examples / "pipeline-qte.json.example").read_text(encoding="utf-8"))
            self.assertEqual(set(pipeline_example), {name for slot in config.slots for name in (slot.ready, slot.clear)})
            for node in pipeline_example.values():
                template = base / "image" / node["recognition"]["param"]["template"][0]
                template.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (2, 2)).save(template)
            (base / "pipeline/qte-packaged-fixture.json").write_text(
                json.dumps(pipeline_example, ensure_ascii=False), encoding="utf-8")
            resource = Resource()
            self.assertTrue(resource.post_bundle(base).wait().succeeded)
            role_case = task["option"]["超弦空间new-角色"]["cases"][0]
            team_case = task["option"]["超弦空间new-配队"]["cases"][0]
            self.assertTrue(resource.override_pipeline(role_case["pipeline_override"]))
            self.assertTrue(resource.override_pipeline(team_case["pipeline_override"]))
            entry = resource.get_node_data("超弦空间new-流程-已进入战斗")
            self.assertEqual(entry["next"][0]["name"], "超弦空间new-战斗循环")
            action = resource.get_node_data("超弦空间new-战斗循环")["action"]["param"]
            self.assertEqual(action["custom_action"], "SuperstringCombat")
            role, team = SuperstringCombat()._load(action["custom_action_param"])
            self.assertEqual((role["character"], role["variant"], team["name"]), ("窈窕谍影", "standard", "默认队伍"))
            self.assertIsNone(QteConfig.parse(team["qte"]))
            validate_nodes(resource, config, base / "image")

            # A clean child process prevents accidentally importing the checkout.
            script = """
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from agent.custom.action.SuperstringCombat import SuperstringCombat
from agent.custom.utils import SuperstringQte
assert Path(SuperstringQte.__file__).parent.is_relative_to(Path.cwd() / 'agent')
assert SuperstringCombat._qte_image_root() == Path.cwd() / 'resource' / 'base' / 'image'
assert SuperstringCombat()._load({})[1]['qte'] == {'enabled': False}
"""
            proc = subprocess.run([sys.executable, "-B", "-I", "-c", script],
                                  cwd=install, capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_real_maafw_matcher_and_callback_for_synthetic_slot2(self):
        # No downloaded, inferred or mock game imagery. Stable seeded patterns
        # are inserted into a synthetic screenshot served by a memory-only controller.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pipeline").mkdir()
            (root / "image").mkdir()
            rng = np.random.default_rng(45)
            frame = np.zeros((720, 1280, 3), np.uint8)
            pipeline = {"Entry": {"action": {
                "type": "Custom", "param": {"custom_action": "SuperstringSyntheticQte"}
            }, "pre_delay": 0, "post_delay": 0}}
            config = json.loads(json.dumps(QTE))
            config["ready_frames"] = 1
            del config["slots"]["1"]["confirm"]
            for name, x, y, paste in [
                ("test-ready1", 1099, 125, False),
                ("test-clear1", 1099, 125, True),
                ("test-ready2", 1099, 260, True),
                ("test-clear2", 1099, 260, False),
                ("战斗逻辑-战斗中", 30, 25, True),
            ]:
                template = rng.integers(10, 245, size=(15, 15, 3), dtype=np.uint8)
                Image.fromarray(template).save(root / "image" / f"{name}.png")
                if paste:
                    frame[y:y+15, x:x+15] = template
                pipeline[name] = {"recognition": {"type": "TemplateMatch", "param": {
                    "roi": [x-3, y-3, 23, 23], "threshold": [0.99], "template": [f"{name}.png"],
                }}}
            (root / "pipeline" / "synthetic.json").write_text(json.dumps(pipeline, ensure_ascii=False), encoding="utf-8")
            clicks = []

            class MemoryController(CustomController):
                def connect(self):
                    return True

                def request_uuid(self):
                    return "synthetic-qte-controller"

                def screencap(self):
                    return frame[:, :, ::-1].copy()  # Maa native images are BGR.

                def get_features(self):
                    return 0  # Use click, not touch_down/touch_up.

                def click(self, x, y):
                    return True  # Memory-only; sends no input to any device.

            class Probe(SuperstringCombat):
                @staticmethod
                def _qte_image_root():
                    return root / "image"

                def _load(self, params):
                    role, team = super()._load(params)
                    team["qte"] = config
                    return role, team

                def _click(self, context, point):
                    clicks.append(tuple(point))
                    return super()._click(context, point)

            resource, controller, tasker, probe = Resource(), MemoryController(), Tasker(), Probe()
            self.assertTrue(resource.post_bundle(root).wait().succeeded)
            self.assertTrue(resource.register_custom_action("SuperstringSyntheticQte", probe))
            self.assertTrue(controller.post_connection().wait().succeeded)
            self.assertTrue(tasker.bind(resource, controller))
            self.assertTrue(tasker.post_task("Entry").wait().succeeded)
            self.assertEqual(clicks, [SW2])
            self.assertEqual(next(iter(probe.states.values()))["qte_state"].outcome, "click_submitted")


if __name__ == "__main__":
    unittest.main()
