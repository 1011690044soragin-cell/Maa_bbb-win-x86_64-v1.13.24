# QTE 合并说明：当前安卓与 PC 安装版

更新时间：2026-12-18T23:22:03。

目标：`C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24`。此前安卓 QTE 已合并；本次使用 PC 增量补丁 0710687，新增原生 Windows 超弦空间 QTE 模式。PC 与安卓均默认关闭真实 QTE 识别，未更换 mab.exe、框架 DLL 或用户设置。

## 使用与学习入口

重新打开程序以加载新增选项。桌面端 → 周期性 → 超弦空间(深渊) → 战斗逻辑 → **PC QTE 自动切人（需标定）**。原默认仍为“切人的通用战斗逻辑”，两个旧选项保持原样。新模式未标定时只执行旧不切人动作 T/Q/E/F/J，不因合并自动按 1/2。

PC 配置：`agent/custom/profiles/superstring/desktop_qte.json`，`qte.enabled=false`。
安卓配置：`agent/custom/profiles/superstring/teams/default.json`，原内容和禁用状态保留。

先看 [学习导航](交付文档/00_学习导航.md)，再读 [05 架构手册的 PC 对照章节](交付文档/05_系统架构学习手册.md) 和 [07 自测题](交付文档/07_学习路线与自测题.md)。七份文档均已更新；PC 原交付说明另存 `交付文档/PC接入说明/`。当前工作区中的学习文档同步更新，原 PC 交付包保持原样。

启用前按 [PC 标定说明](docs/qte-calibration-pc/README.md) 准备两槽 READY/CLEAR 独立模板、固定 ROI 和真实 1280×720 Maa 整帧验证，确认实际换人键为1/2。不能用普通冷却完成图代替 QTE，也不能按游戏设置1600×900猜识别网格。没有真图标定或实机结果时保持关闭。

## 本次改动与保留

- 新增 `DesktopSuperstringQte.py`，复用共用 SuperstringQte；使用 PC HUD、PC profile 和独立 ClickKey49/50。
- `agent/CustomFile.py` 仅增加导入与 `resource.custom_action` 注册。安装目录已有 resource 注册方式，未整份覆盖为来源源码的 AgentServer 版本；原注册 AST 保持一致。
- `tasks/周期性/超弦空间.json` 新增第三个 case；`resource/resource_win32/pipeline/周期性任务/超弦空间/PC-QTE.json` 新增战中与两个按键节点。
- 三个 PC 标定说明/示例文件保持为文档，不放入活动资源；新增 PC 测试适配源码 assets 和发行目录两种布局。
- 原安卓 SuperstringCombat.py、SuperstringQte.py、teams/default.json 经 SHA-256 核对保持一致。源码补丁的 assets/tasks 与 assets/resource 映射到安装目录 tasks 与 resource。

## 当前 Windows 验证结果

Python3.12.16，MaaFw Python绑定5.16.1，显式加载本机 `maafw/MaaFramework.dll` v5.16.1。

| 本次运行 | 结果 |
|---|---|
| PC模拟回调 | 12/12通过 |
| PC真实资源与内存键盘动作 | 2/2通过，含四种官方Win32资源组合 |
| 原安卓QTE测试文件 | 23通过、2跳过 |
| 合计 | **39项：37通过、2跳过；0失败/错误** |

两项跳过为：发行目录没有源码 tools/install.py，无法执行源码打包测试；当前 Windows 无法创建符号链接，该用例其他坏路径/坏图/超尺寸检查已执行。未重跑来源文档中的旧9项回归文件，未进行全仓验证。另用真实 Resource 执行新增装饰器，核对默认配置禁用；写回后检查安装路径导入和逐文件哈希。

以上原生测试用合成帧和内存控制器，不连接游戏，不证明 PrintWindow/Seize 实机输入或 GUI 内嵌 Agent 联机成功。未给出真实误检、漏检、时延或换人成功率。PC来源材料的Linux48/48、安卓历史34/34是各自环境记录，不能相加为本次结果。

## 备份、来源与恢复

本次审计目录：`development-notes/pc-qte-merge-20261218-v1/`。包含 `manifest.json`、`baseline.json`、本机 `windows-validation.log`、`validation-summary.json`、`installed-smoke.log`、合并脚本与原 PC 交付材料。被覆盖文件的原件位于 `backup/installation/`，按原相对路径存放；工作区文档原件在 `backup/workspace/`。

恢复前退出程序。按 manifest.json 的 scope 和 path：原先存在的文件从对应 backup 复制回去；本次新增文件只在其当前哈希仍等于 merged_sha256 时移除，以免误删后续改动。上次安卓合并的独立备份仍位于 `development-notes/qte-merge-20261218-221934/`。
