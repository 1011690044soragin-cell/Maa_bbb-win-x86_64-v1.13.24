"""QTE evidence adapter and per-task policy; neither one sends controller input."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path, PurePosixPath, PureWindowsPath

from PIL import Image


NORMALIZED_FRAME_SIZE = (1280, 720)


class Cue(Enum):
    UNKNOWN = auto()
    CLEAR = auto()
    READY = auto()


@dataclass(frozen=True)
class SlotConfig:
    ready: str
    clear: str
    confirm: str | None = None


@dataclass(frozen=True)
class QteConfig:
    size: tuple[int, int]
    slots: tuple[SlotConfig, SlotConfig]
    ready_frames: int = 2
    clear_frames: int = 2
    confirm_timeout_ms: int = 750
    cooldown_ms: int = 350
    max_frame_age_ms: int = 500

    @classmethod
    def parse(cls, value):
        if value is None:
            return None
        if not isinstance(value, dict) or type(value.get("enabled", False)) is not bool:
            raise ValueError("qte 必须是含布尔 enabled 的对象")
        if not value.get("enabled", False):
            return None

        def names(value, label, required=True):
            if value is None and not required:
                return None
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"qte.{label} 必须是有效节点名")
            return value

        def integer(key, default, lo, hi):
            val = value.get(key, default)
            if type(val) is not int or not lo <= val <= hi:
                raise ValueError(f"qte.{key} 必须是 {lo}–{hi} 的整数")
            return val

        size = value.get("frame_size")
        if (not isinstance(size, list) or len(size) != 2
                or any(type(n) is not int for n in size) or tuple(size) != NORMALIZED_FRAME_SIZE):
            raise ValueError("qte.frame_size 仅支持已标定的 [1280,720]，不自动缩放")
        slots = value.get("slots")
        if not isinstance(slots, dict) or set(slots) != {"1", "2"}:
            raise ValueError("qte.slots 必须且只包含 1、2")
        parsed = []
        for index in ("1", "2"):
            slot = slots[index]
            if not isinstance(slot, dict):
                raise ValueError(f"qte.slots.{index} 必须是对象")
            parsed.append(SlotConfig(
                names(slot.get("ready"), f"slots.{index}.ready"),
                names(slot.get("clear"), f"slots.{index}.clear"),
                names(slot.get("confirm"), f"slots.{index}.confirm", False),
            ))
        all_names = [name for slot in parsed for name in (slot.ready, slot.clear, slot.confirm) if name]
        if len(set(all_names)) != len(all_names):
            raise ValueError("qte 节点不能跨槽或跨用途复用")
        return cls(
            tuple(size), tuple(parsed),
            ready_frames=integer("ready_frames", 2, 1, 8),
            clear_frames=integer("clear_frames", 2, 1, 8),
            confirm_timeout_ms=integer("confirm_timeout_ms", 750, 100, 3000),
            cooldown_ms=integer("cooldown_ms", 350, 0, 5000),
            max_frame_age_ms=integer("max_frame_age_ms", 500, 25, 2000),
        )


def _node_templates(context, name, size):
    try:
        node = context.get_node_data(name)
        recognition = node["recognition"]
        params = recognition["param"]
        roi = params["roi"]
        templates = params["template"]
        w, h = size
        if (recognition["type"] == "TemplateMatch" and node.get("enabled", True)
                and not node.get("inverse", False)
                and params.get("roi_offset", [0, 0, 0, 0]) == [0, 0, 0, 0]
                and isinstance(roi, list) and len(roi) == 4 and all(type(v) is int for v in roi)
                and 0 <= roi[0] < w and 0 <= roi[1] < h and 0 < roi[2] <= w - roi[0] and 0 < roi[3] <= h - roi[1]
                and not (roi[2] == w and roi[3] == h)
                and isinstance(templates, list) and templates and all(isinstance(t, str) and t for t in templates)):
            return templates, tuple(roi[2:])
    except Exception:
        # A node that can't be positively validated must never drive a click.
        pass
    raise ValueError(f"QTE 节点 {name} 缺失或不是已启用的带固定 ROI 的 TemplateMatch")


def validate_nodes(context, config, image_root):
    """Require a fixed ROI and real, distinct image files in the base resource."""
    try:
        root = Path(image_root).resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError("QTE 无法定位 base/image 目录") from exc
    used_templates = set()
    for slot in config.slots:
        for name in (slot.ready, slot.clear, slot.confirm):
            if not name:
                continue
            templates = set()
            template_files, (roi_w, roi_h) = _node_templates(context, name, config.size)
            for template in template_files:
                relative = PurePosixPath(template.replace("\\", "/"))
                if relative.is_absolute() or PureWindowsPath(template).drive or ".." in relative.parts:
                    raise ValueError(f"QTE 节点 {name} 的模板必须是相对于 base/image 的文件")
                try:
                    path = (root / relative).resolve()
                    if not path.is_relative_to(root) or not path.is_file():
                        raise ValueError(f"QTE 节点 {name} 缺少模板文件或模板不在 base/image：{template}")
                    with Image.open(path) as image:
                        if image.width > roi_w or image.height > roi_h:
                            raise ValueError(f"QTE 节点 {name} 的模板超过 ROI：{template}")
                        image.verify()
                except (OSError, RuntimeError, SyntaxError, Image.DecompressionBombError) as exc:
                    raise ValueError(f"QTE 节点 {name} 的模板无法读取：{template}") from exc
                templates.add(path)
            if used_templates & templates:
                raise ValueError(f"QTE 节点 {name} 与其他证据复用了模板")
            used_templates |= templates


def recognition_hit(context, name, image):
    if not name:
        return None
    try:
        result = context.run_recognition(name, image)
        return None if result is None else bool(result.hit)
    except Exception:
        return None


def observe(context, config, image):
    cues = []
    for slot in config.slots:
        ready = recognition_hit(context, slot.ready, image)
        clear = recognition_hit(context, slot.clear, image)
        if ready is True and clear is False:
            cues.append(Cue.READY)
        elif clear is True and ready is False:
            cues.append(Cue.CLEAR)
        else:
            cues.append(Cue.UNKNOWN)
    return tuple(cues)


@dataclass
class SlotState:
    armed: bool = True
    ready_count: int = 0
    clear_count: int = 0


@dataclass
class Pending:
    slot: int
    deadline: float
    confirm_was_absent: bool


@dataclass
class QteState:
    slots: tuple[SlotState, SlotState] = field(default_factory=lambda: (SlotState(), SlotState()))
    pending: Pending | None = None
    cooldown_until: float = 0.0
    outcome: str | None = None

    def gap(self):
        """Break consecutive proof and cancel the wait, but keep consumed cue locks."""
        for slot in self.slots:
            slot.ready_count = slot.clear_count = 0
        if self.pending is None:
            return False
        self.pending = None
        self.outcome = "observation_lost_unconfirmed"
        return True

    def step(self, config, cues, now, confirmed=None):
        """Return a switch slot (1/2), 0 for ordinary actions, or None to wait."""
        for state, cue in zip(self.slots, cues):
            state.ready_count = min(config.ready_frames, state.ready_count + 1) if cue is Cue.READY else 0
            state.clear_count = min(config.clear_frames, state.clear_count + 1) if cue is Cue.CLEAR else 0
            if self.pending is not None:
                if cue is not Cue.CLEAR:
                    state.armed = False
            elif state.clear_count >= config.clear_frames:
                state.armed = True
        if self.pending is not None:
            pending = self.pending
            if now >= pending.deadline:
                outcome = "timeout_unconfirmed"
            elif pending.confirm_was_absent and confirmed is True:
                outcome = "visually_confirmed"
            elif self.slots[pending.slot - 1].clear_count >= config.clear_frames:
                outcome = "cue_cleared_unconfirmed"
            else:
                return None
            self.pending = None
            self.outcome = outcome
            # Frame after a switch may reflect slot reordering. Do not act on the
            # most recent READY unless a subsequent independent CLEAR rearms it.
            for state, cue in zip(self.slots, cues):
                if cue is Cue.CLEAR and state.clear_count >= config.clear_frames:
                    state.armed = True
            return 0
        if now >= self.cooldown_until:
            for index, state in enumerate(self.slots, 1):
                if state.armed and state.ready_count >= config.ready_frames:
                    return index
        return 0

    def dispatched(self, config, slot, now, succeeded, confirm_absent):
        # The switch changes slot occupancy: consume both slots until each has
        # CLEAR evidence collected *after* dispatch, even if one was CLEAR now.
        for state in self.slots:
            state.armed = False
            state.ready_count = state.clear_count = 0
        self.cooldown_until = now + config.cooldown_ms / 1000
        if succeeded:
            self.pending = Pending(slot, now + config.confirm_timeout_ms / 1000, confirm_absent)
            self.outcome = "click_submitted"
        else:
            self.outcome = "controller_failed"
