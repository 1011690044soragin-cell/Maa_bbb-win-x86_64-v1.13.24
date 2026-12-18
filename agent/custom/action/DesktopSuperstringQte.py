"""Opt-in Windows Abyss adapter: reuse QTE policy, dispatch only native key actions."""

import json
import time
from collections import OrderedDict, deque
from pathlib import Path

from maa.custom_action import CustomAction

from agent.custom.utils.SuperstringQte import QteConfig, QteState, observe, recognition_hit, validate_nodes


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROFILE_PATH = Path(__file__).resolve().parents[1] / "profiles" / "superstring" / "desktop_qte.json"
STOCK = "超限空间战斗-不切人-乱打战斗逻辑-战中"
KEY_NODES = {
    1: ("超弦空间-PC-QTE-按1", (49,)),
    2: ("超弦空间-PC-QTE-按2", (50,)),
}
NORMAL_KEYS = (84, 81, 69, 70, 74)  # Stock PC Abyss T/Q/E/F/J.
CALIBRATION_PREFIX = "超弦空间-PC-QTE-本地标定-"


class DesktopSuperstringQte(CustomAction):
    def __init__(self):
        super().__init__()
        self.states = OrderedDict()
        self._reported = deque(maxlen=32)

    @staticmethod
    def _image_root():
        installed = PROJECT_ROOT / "resource" / "resource_win32" / "image"
        return installed if installed.parent.is_dir() else PROJECT_ROOT / "assets" / "resource" / "resource_win32" / "image"

    @staticmethod
    def _load():
        profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        if not isinstance(profile, dict):
            raise ValueError("PC QTE 档案必须是对象")
        config = QteConfig.parse(profile.get("qte"))
        if config and any(not name.startswith(CALIBRATION_PREFIX)
                          for slot in config.slots for name in (slot.ready, slot.clear, slot.confirm) if name):
            raise ValueError(f"PC QTE 只接受 {CALIBRATION_PREFIX} 节点，不能套用安卓档案")
        return config

    def _error(self, message):
        if message not in self._reported:
            self._reported.append(message)
            print(f"DesktopSuperstringQte: {message}", flush=True)

    def _state(self, task_id):
        if task_id is None:
            return None
        if task_id not in self.states:
            self.states[task_id] = {"qte": QteState()}
        self.states.move_to_end(task_id)
        if len(self.states) > 64:
            self.states.popitem(last=False)
        return self.states[task_id]

    @staticmethod
    def _gap(entry):
        if entry:
            entry.pop("last_observation", None)
            if entry["qte"].gap():
                print(f"DesktopSuperstringQte: {entry['qte'].outcome}", flush=True)

    @staticmethod
    def _keys_match(context, name, expected):
        try:
            node = context.get_node_data(name)
            if not isinstance(node, dict) or not node.get("enabled", True):
                return False
            action = node["action"]
            if action["type"] != "ClickKey":
                return False
            keys = action["param"]["key"]
            if type(keys) is int:
                keys = [keys]
            return (isinstance(keys, (list, tuple))
                    and all(type(key) is int for key in keys) and tuple(keys) == expected)
        except (TypeError, KeyError, AttributeError, RuntimeError, OSError):
            return False

    @staticmethod
    def _issue(context, name):
        if context.tasker.stopping:
            return False
        try:
            result = context.run_action(name)
            return bool(result is not None and result.success)
        except Exception as exc:
            print(f"DesktopSuperstringQte: {name} 失败：{type(exc).__name__}: {exc}", flush=True)
            return False

    def _stock(self, context, started, max_age):
        if context.tasker.stopping:
            return False
        if not self._keys_match(context, STOCK, NORMAL_KEYS):
            self._error("PC 原出招节点不存在或不是预期的 ClickKey T/Q/E/F/J")
            return False
        if time.monotonic() - started > max_age:
            return True
        return self._issue(context, STOCK)

    def run(self, context, argv):
        entry = self._state(getattr(getattr(argv, "task_detail", None), "task_id", None))
        if context.tasker.stopping:
            self._gap(entry)
            return False
        started = time.monotonic()
        try:
            frame = context.tasker.controller.post_screencap().wait().get()
        except Exception:
            frame = None
        if frame is None:
            self._gap(entry)
            return False
        # Re-check the stock PC HUD on the fresh frame used for QTE, not an
        # earlier callback's hint and not an Android HUD.
        if recognition_hit(context, STOCK, frame) is not True:
            self._gap(entry)
            return not context.tasker.stopping
        if context.tasker.stopping:
            self._gap(entry)
            return False
        try:
            config = self._load()
        except (OSError, ValueError) as exc:
            self._error(f"PC QTE 档案无效，保留不切人出招：{exc}")
            config = None
        max_age = config.max_frame_age_ms / 1000 if config else 0.5
        if not entry or not config or getattr(frame, "shape", ())[:2] != (720, 1280):
            self._gap(entry)
            return self._stock(context, started, max_age)
        if entry.get("config") != config:
            entry["config"] = config
            self._gap(entry)
            try:
                validate_nodes(context, config, self._image_root())
                entry["valid"] = True
            except ValueError as exc:
                self._error(f"PC QTE 标定不可用，保留不切人出招：{exc}")
                entry["valid"] = False
        if not entry["valid"]:
            return self._stock(context, started, max_age)

        state = entry["qte"]
        cues = observe(context, config, frame)
        confirm_node = config.slots[state.pending.slot - 1].confirm if state.pending else None
        confirmation = recognition_hit(context, confirm_node, frame)
        now = time.monotonic()
        if context.tasker.stopping or now - started > max_age:
            self._gap(entry)
            return not context.tasker.stopping
        # The outer battle HUD may stop calling us between rooms. Do not
        # assemble a "consecutive" streak from observations across that gap.
        previous = entry.get("last_observation")
        if previous is not None and now - previous > max_age:
            self._gap(entry)
        entry["last_observation"] = now
        prior = state.outcome
        target = state.step(config, cues, now, confirmation)
        if prior != state.outcome:
            print(f"DesktopSuperstringQte: {state.outcome}", flush=True)
        if target == 0:
            return self._stock(context, started, max_age)
        if target is None:
            return True
        name, keys = KEY_NODES[target]
        if not self._keys_match(context, name, keys):
            state.dispatched(config, target, now, False, False)
            state.outcome = "invalid_key_node"
            self._error(f"槽{target} 不是预期的单键 ClickKey，保留不切人出招")
            return self._stock(context, started, max_age)
        before = recognition_hit(context, config.slots[target - 1].confirm, frame)
        if context.tasker.stopping or time.monotonic() - started > max_age:
            self._gap(entry)
            return not context.tasker.stopping
        sent = self._issue(context, name)
        state.dispatched(config, target, time.monotonic(), sent, before is False)
        print(f"DesktopSuperstringQte: 槽{target} {state.outcome}", flush=True)
        return not context.tasker.stopping
