# Windows 桌面端 QTE：仅供标定的示例

**当前真实识别关闭。** 本目录的 `.example` 不会被 Maa 自动加载。Pipeline 的 `roi: [0,0,0,0]` 是故意无效的占位符，节点也故意关闭。不能照抄模板路径、把局部截图直接当坐标、拿冷却完成当 QTE，或用槽 2 素材假装槽 1。

1. 在原生 Windows 游戏、相同 Maa 控制器和截图后端导出 **1280×720 实际识别整帧**。1600×900 窗口虽是 16:9，但实际 Maa 帧必须核对，不按配置猜缩放。至少提供「仅槽 1 触发」「仅槽 2 触发」「两槽都未触发（最好包含普通技能转好）」三种整帧；另用不同战斗的正负样本、切换录像验证，不用标定图自己证明准确率。确认实际默认数字键 1/2 未被重映射。
2. 分别裁两槽的 READY/CLEAR **明确视觉特征**，得到四个不同的 PNG。放于源码的 `assets/resource/resource_win32/image/qte-pc-local/`，或运行目录的 `resource/resource_win32/image/qte-pc-local/`。缺任一必要证据不要启用，识别不到 READY 不等于 CLEAR。若使用独立切换确认模板，另加 `confirm` 节点，必须独立于亮／灭特征，且不能把点击返回成功说成实际换人。
3. 在 `resource_win32/pipeline/` 下创建 PC 标定本地 JSON（源码路径多一个 `assets/resource/` 前缀，完整路径是 `assets/resource/resource_win32/pipeline/`）。从 `pipeline-qte-pc.json.example` 抄结构，而不抄无效坐标：填写各槽真实 ROI、验证阈值、保持节点名前缀 `超弦空间-PC-QTE-本地标定-`；检查模板存在，确认后把这些节点设为 `enabled: true`。不要改原版 PC/安卓战中模板。
4. 将队伍式设置写入 PC 专用 `agent/custom/profiles/superstring/desktop_qte.json`（不是安卓 `teams/default.json`）。仅在数据验证完成后把 `qte.enabled` 设为 `true`，重新加载资源并启动新任务。
5. 原生 PC 的「周期性 → 超弦空间(深渊) → 战斗逻辑」选「PC QTE 自动切人（需标定）」。原默认还是「切人的通用战斗逻辑」；若只想保留旧行为，不必改原选择。新模式未标定时不是旧的自动乱切人，而是只走原不切人 T/Q/E/F/J（保持该旧节点的真实键值，不声称适配所有自定义键位）。它不会串用安卓坐标或切人的触屏动作。

QTE 只发单一 PC ClickKey 1/2。切换无确认会超时恢复；两个槽须各自稳定识别到 CLEAR 后才接受下一次触发。超出有效帧年龄或两帧间长间断时，停止使用旧连续判定。当前源码切换机制已用合成画面、内存模拟键盘验证；没有真实识别阈值、触发时延或 Windows 游戏验证报告。
