# QTE 标定：真实素材未随分支提供

这是**未标定示例**，默认关；不要把示例坐标、阈值或单元测试所生成的随机纹理当成游戏识别素材。旧队伍文件没有 `qte`、已有 `qte.enabled=false`，效果都一样：沿用原出招。该实现只接入安卓端的「超弦空间new」自定义出招表，不改旧战斗及乐土。固定 `rotation` 和 QTE 动态切换同时配置时，固定轮转仍生效，QTE 不执行。

## 实际启用前

1. 收集同一 Windows/MuMu 运行环境下、由 Maa 捕获的归一化 1280×720 整帧（不要对截屏缩放），分别包含槽 1、槽 2 提示亮起和明确非活动状态。另留独立短录像覆盖同时亮、持续亮、亮灭、换人动画与战斗退出。先核实帧大小、Maa 的归一化坐标及两个实机点击点，不以 Windows 窗口的物理坐标直接替代。该版本的 QTE 不自动缩放；其他帧尺寸（就算也是 16:9）只保留原出招。
2. 从标定集分别裁出 `slot1-ready.png`、`slot1-clear.png`、`slot2-ready.png`、`slot2-clear.png`，用真实的正证据给出“亮”和“灭”，不要用“未匹配到亮”当“灭”。每个 PNG 文件必须独立。源码放在 `assets/resource/base/image/qte-local/`，安装包则为 `resource/base/image/qte-local/`。如果某个按钮暂无可靠的两类证据，保持禁用。
3. 修改 `pipeline-qte.json.example` 中的 ROI 与阈值，把校验后的节点存为 `qte-local.json` 放在相应 `resource/base/pipeline/`（源码路径多一个 `assets/`）。生产四节点必须是启用的 `TemplateMatch`；不要用 `DirectHit`，不要共用模板。使用固定范围，不用全屏范围或动态 ROI；保持 `roi_offset` 为零。标定 PNG 不放在 `docs/`。
4. 将 `team-qte.json.example` 中整个 `qte` 区块合并到实际使用的 `agent/custom/profiles/superstring/teams/default.json`（保留原 `opening`、`cycle`），确认分辨率和节点名一致。仅当全套必需文件齐全、离线回放已经核对后，才设 `enabled: true`。更换任何模板或改配置后，重新加载资源并开始新任务；节点校验在每个任务首次启用该配置时执行。
5. 可选：若有独立证据能正面辨认换入前台的角色，在对应槽增加 `"confirm": "独立节点名"`，在同一管线和素材目录定义另一个独立模板。投递前确认节点明确未命中，之后的新鲜帧命中，才记录 `visually_confirmed`；没有独立证据时留空。灯灭或点击返回成功不等于换人已确认。

## 调整与排查
- 未知、互相矛盾或陈旧的观测不发 QTE 点击。同一次切换后两槽都要各自重新观察到连续明确暗态，否则不受理下一次亮起；可能错过紧邻提示，这是保守选择。
- `ready_frames` / `clear_frames` 是连续回调帧数，不是已测毫秒；`cooldown_ms` 只限制下一次切人，`confirm_timeout_ms` 管理等待反馈，`max_frame_age_ms` 从请求截图开始算。原 Pipeline 中保留 `rate_limit:100`，不代表真的每 100 ms 拿到一帧。
- `click_submitted` = 控制器返回成功；`cue_cleared_unconfirmed`、`timeout_unconfirmed` 或 `observation_lost_unconfirmed` 都不等于游戏已切换。控制器失败默认不重发当前持续提示；下一次正常战斗回调继续原出招位置。节流和恢复不重置武器冷却。
- 先在独立已标注回放上核对判定，再在设备上复测延迟、停机和恢复。测试中的内存控制器不连接 Maa 前端、设备或游戏，也没有推导实机准确率或端到端延迟。
