"""MuMu 超弦空间战斗执行器。

战斗动作放在 agent/custom/profiles/superstring 下的 roles 和 teams 中，任务选项只负责选择档案。
每次节点重入只执行一个动作并重新检查战斗 HUD，避免结算画面继续点击技能。
"""

from __future__ import annotations

import json
import time
from collections import OrderedDict, deque
from pathlib import Path

from maa.custom_action import CustomAction

from agent.custom.utils.SuperstringQte import QteConfig, QteState, observe, recognition_hit, validate_nodes


CONFIG_ROOT = Path(__file__).resolve().parents[1] / "profiles" / "superstring"
DEFAULT_TOUCH_ACTIONS = {
    "attack": [1173, 615],
    "weapon": [1045, 512],
    "ultimate": [1184, 466],
    "dodge": [1028, 649],
    # 超弦空间这里是队友切换按钮，不能沿用乐土的“助战”命名。
    "switch_1": [1208, 147],
    "switch_2": [1203, 285],
    "star_ring": [914, 565],
    "jump": [1069, 373],
}


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"配置必须是对象：{path.name}")
    return value


class SuperstringCombat(CustomAction):
    def __init__(self):
        super().__init__()
        self.states = OrderedDict()
        self._reported_qte_errors = deque(maxlen=32)

    def _load_role(self, role, variant):
        role_candidates = (
            CONFIG_ROOT / "roles" / f"{variant}.json",
            CONFIG_ROOT / "roles" / f"{role}_{variant}.json",
        )
        role_path = next((path for path in role_candidates if path.is_file()), None)
        role_config = _read_json(role_path) if role_path else None
        if role_config is None:
            for path in sorted((CONFIG_ROOT / "roles").glob("*.json")):
                try:
                    candidate = _read_json(path)
                except (OSError, ValueError, json.JSONDecodeError):
                    continue
                if candidate.get("character") == role and candidate.get("variant") == variant:
                    role_config = candidate
                    break
        if role_config is None:
            raise FileNotFoundError(f"未找到角色档案：{role}/{variant}")
        if role_config.get("character") != role:
            raise ValueError(f"角色档案与选择不一致：{role}")
        return role_config

    def _load(self, params):
        role = str(params.get("role", "窈窕谍影"))
        variant = str(params.get("variant", "standard"))
        team = str(params.get("team", "default"))
        team_path = CONFIG_ROOT / "teams" / f"{team}.json"
        role_config = self._load_role(role, variant)
        team_config = _read_json(team_path)
        return role_config, team_config

    @staticmethod
    def _fighting(context, image):
        for node in ("战斗逻辑-战斗中", "角色战斗-生命HUD"):
            try:
                result = context.run_recognition(node, image)
            except Exception:
                continue
            if result and result.hit:
                return True
        return False

    @staticmethod
    def _actions(role_config, team_config):
        actions = []
        for action in team_config.get("opening", []):
            actions.append({"action": action, "interval_ms": 180})
        actions.extend(team_config.get("cycle", []))
        if not actions:
            actions = [{"action": action, "interval_ms": 180} for action in role_config.get("cycle", [])]
        return [item if isinstance(item, dict) else {"action": item, "interval_ms": 180} for item in actions]

    @staticmethod
    def _click(context, point):
        try:
            result = context.tasker.controller.post_click(int(point[0]), int(point[1])).wait()
            return bool(result and result.succeeded)
        except Exception as exc:
            print(f"SuperstringCombat 点击失败：{type(exc).__name__}: {exc}", flush=True)
            return False

    def _state(self, task_id):
        state = self.states.setdefault(task_id, {"index": 0, "last": {}})
        self.states.move_to_end(task_id)
        if len(self.states) > 64:
            self.states.popitem(last=False)
        return state

    def _qte_error(self, message):
        if message not in self._reported_qte_errors:
            self._reported_qte_errors.append(message)
            print(f"SuperstringCombat QTE 未启用：{message}", flush=True)

    @staticmethod
    def _qte_gap(state):
        qte = state.get("qte_state")
        if qte and qte.gap():
            print(f"SuperstringCombat QTE：{qte.outcome}", flush=True)

    @staticmethod
    def _qte_image_root():
        install = Path(__file__).resolve().parents[3]
        packaged = install / "resource" / "base" / "image"
        return packaged if packaged.is_dir() else install / "assets" / "resource" / "base" / "image"

    def _qte_step(self, context, state, role, team, image, frame_started):
        """Return None to fall through; True/False means this callback is handled."""
        try:
            config = QteConfig.parse(team.get("qte"))
        except ValueError as exc:
            self._qte_gap(state)
            self._qte_error(str(exc))
            return None
        if config is None:
            self._qte_gap(state)
            return None
        if team.get("rotation"):
            self._qte_gap(state)
            self._qte_error("不与固定 rotation 同时执行，保留固定轮转")
            return None
        shape = getattr(image, "shape", ())
        if len(shape) < 2 or (shape[1], shape[0]) != config.size:
            self._qte_gap(state)
            self._qte_error(f"截图尺寸未标定，期望 {config.size}")
            return None
        if state.get("qte_config") != config:
            state["qte_config"] = config
            try:
                validate_nodes(context, config, self._qte_image_root())
                state["qte_valid"] = True
            except ValueError as exc:
                state["qte_valid"] = False
                self._qte_error(str(exc))
            self._qte_gap(state)
        if not state.get("qte_valid"):
            return None
        if "qte_state" not in state:
            state["qte_state"] = QteState()
        qte = state["qte_state"]
        cues = observe(context, config, image)
        confirm_node = config.slots[qte.pending.slot - 1].confirm if qte.pending else None
        confirmation = recognition_hit(context, confirm_node, image)
        now = time.monotonic()
        max_age = config.max_frame_age_ms / 1000
        if context.tasker.stopping:
            self._qte_gap(state)
            return False
        if now - frame_started > max_age:
            self._qte_gap(state)
            return None
        previous_outcome = qte.outcome
        target = qte.step(config, cues, now, confirmation)
        if previous_outcome != qte.outcome:
            print(f"SuperstringCombat QTE：{qte.outcome}", flush=True)
        if target == 0:
            return None
        if target is None:
            return True
        action = f"switch_{target}"
        touch_actions = role.get("touch_actions", {})
        point = touch_actions.get(action, DEFAULT_TOUCH_ACTIONS.get(action)) if isinstance(touch_actions, dict) else None
        width, height = config.size
        if (not isinstance(point, (tuple, list)) or len(point) != 2
                or not all(type(v) is int for v in point)
                or not (0 <= point[0] < width and 0 <= point[1] < height)):
            qte.dispatched(config, target, now, False, False)
            qte.outcome = "invalid_switch_coordinate"
            self._qte_error(f"{action} 坐标不在标定的截图范围内")
            return None
        confirm_node = config.slots[target - 1].confirm
        before_click = recognition_hit(context, confirm_node, image)
        if context.tasker.stopping:
            self._qte_gap(state)
            return False
        if time.monotonic() - frame_started > max_age:
            self._qte_gap(state)
            return None
        sent = self._click(context, point)
        qte.dispatched(config, target, time.monotonic(), sent, before_click is False)
        print(f"SuperstringCombat QTE 槽{target}：{qte.outcome}", flush=True)
        # Even a failed click is a dispatched action for this callback. Do not
        # follow it immediately with an attack: a failure need not prove no input.
        return True

    def _run_rotation(self, context, state, role_config, team_config, params, now):
        """按队伍 rotation 分阶段执行，只有配置明确要求时才切换角色。"""
        rotation = team_config.get("rotation")
        if not isinstance(rotation, list) or not rotation:
            return None
        phase_index = int(state.get("phase", 0)) % len(rotation)
        phase = rotation[phase_index]
        if not isinstance(phase, dict):
            raise ValueError(f"队伍 rotation 第 {phase_index + 1} 项必须是对象")

        phase_started = state.get("phase_started")
        if phase_started is None:
            switch_action = phase.get("switch")
            if switch_action:
                point = DEFAULT_TOUCH_ACTIONS.get(str(switch_action))
                if not point or not self._click(context, point):
                    return False
                state["last"][str(switch_action)] = now
            state["phase_started"] = now
            state["index"] = 0
            state["last"] = {}
            return True

        duration = float(phase.get("duration_s", 0))
        if duration > 0 and now - float(phase_started) >= duration:
            state["phase"] = (phase_index + 1) % len(rotation)
            state.pop("phase_started", None)
            state["index"] = 0
            state["last"] = {}
            return True

        phase_role = str(phase.get("role", params.get("role", "窈窕谍影")))
        phase_variant = str(phase.get("variant", params.get("variant", "standard")))
        phase_config = self._load_role(phase_role, phase_variant)
        actions = phase.get("cycle") or phase_config.get("cycle", [])
        actions = [item if isinstance(item, dict) else {"action": item, "interval_ms": 180} for item in actions]
        if not actions:
            raise ValueError(f"角色阶段没有可执行动作：{phase_role}/{phase_variant}")
        for _ in range(len(actions)):
            item = actions[state["index"] % len(actions)]
            state["index"] = (state["index"] + 1) % len(actions)
            action = str(item.get("action", "attack"))
            interval = float(item.get("interval_ms", 180)) / 1000.0
            if now - state["last"].get(action, -1000.0) < interval:
                continue
            point = phase_config.get("touch_actions", {}).get(action) or DEFAULT_TOUCH_ACTIONS.get(action)
            if not point or len(point) != 2:
                raise ValueError(f"角色阶段缺少触摸坐标：{phase_role}/{action}")
            if not self._click(context, point):
                return False
            state["last"][action] = now
            return True
        return True

    def run(self, context, argv):
        raw = getattr(argv, "custom_action_param", None)
        if isinstance(raw, str):
            try:
                raw = json.loads(raw or "{}")
            except json.JSONDecodeError:
                raw = None
        params = raw if isinstance(raw, dict) else {}

        try:
            role_config, team_config = self._load(params)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"SuperstringCombat 配置错误：{exc}", flush=True)
            return False

        task_id = getattr(getattr(argv, "task_detail", None), "task_id", None)
        state = self._state(task_id)
        if context.tasker.stopping:
            self._qte_gap(state)
            return False
        frame_started = time.monotonic()
        try:
            image = context.tasker.controller.post_screencap().wait().get()
        except Exception:
            self._qte_gap(state)
            return False
        if image is None:
            self._qte_gap(state)
            return False
        if not self._fighting(context, image):
            self._qte_gap(state)
            return True

        actions = self._actions(role_config, team_config)
        if not actions:
            print("SuperstringCombat 没有可执行的动作", flush=True)
            return False

        if task_id is not None:
            qte_result = self._qte_step(context, state, role_config, team_config, image, frame_started)
            if qte_result is not None:
                return qte_result
        if context.tasker.stopping:
            self._qte_gap(state)
            return False
        now = time.monotonic()
        if team_config.get("rotation"):
            try:
                rotated = self._run_rotation(context, state, role_config, team_config, params, now)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                print(f"SuperstringCombat 队伍轮转配置错误：{exc}", flush=True)
                return False
            if rotated is not None:
                return rotated

        for _ in range(len(actions)):
            item = actions[state["index"] % len(actions)]
            state["index"] = (state["index"] + 1) % len(actions)
            action = str(item.get("action", "attack"))
            interval = float(item.get("interval_ms", 180)) / 1000.0
            if now - state["last"].get(action, -1000.0) < interval:
                continue
            point = role_config.get("touch_actions", {}).get(action) or DEFAULT_TOUCH_ACTIONS.get(action)
            if not point or len(point) != 2:
                print(f"SuperstringCombat 缺少触摸坐标：{action}", flush=True)
                return False
            if context.tasker.stopping:
                return False
            if not self._click(context, point):
                return False
            state["last"][action] = now
            return True
        return True
