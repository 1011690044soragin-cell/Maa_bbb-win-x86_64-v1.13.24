import json
import shutil
from pathlib import Path

WORK = Path(__file__).resolve().parent
STAGE = WORK / 'staging'
DOCS = STAGE / '交付文档'
SOURCE = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb_v1.13.24_PC_QTE_补丁与说明')
summary = json.loads((WORK / 'validation-summary.json').read_text(encoding='utf-8'))
assert summary['passed'] == 37 and summary['skipped'] == 2 and not summary['failures'] and not summary['errors']

sections = {
'01_源码架构分析.md': '''
## PC 合并更新：从桌面端入口追到数字键

本次新增的是原生 Windows 路径。上文安卓基线分析仍适用于「超弦空间new」；当前程序另外支持桌面端「周期性 → 超弦空间(深渊) → 战斗逻辑 → PC QTE 自动切人（需标定）」。选择原来的两个战斗选项仍走原逻辑，默认项仍是「切人的通用战斗逻辑」。

| 追踪顺序 | 当前安装目录中的路径或符号 | 要核对的事实 |
|---|---|---|
| 1 | `interface.json` 的桌面端和资源列表 | Win32 控制器；键鼠、纯键盘与繁中组合均先加载 base，再加载 resource_win32。 |
| 2 | `tasks/周期性/超弦空间.json` → `超限空间战斗逻辑` | 第三项新增 PC QTE；原两个 case 与 default_case 保留。 |
| 3 | `resource/resource_win32/pipeline/周期性任务/超弦空间/PC-QTE.json` | `超弦空间-PC-QTE-战中` 用原 PC 战中模板门控，Custom 名为 DesktopSuperstringQte；按1/按2节点分别只发 VK49/VK50。 |
| 4 | `agent/CustomFile.py` | 当前安装版本用 `@resource.custom_action("DesktopSuperstringQte")` 注册；原交付源码用 AgentServer。本次沿用安装目录的既有方式，其他注册保持原样。 |
| 5 | `agent/custom/action/DesktopSuperstringQte.py` | `run` 重新取帧并检查 PC HUD，`_load` 读独立 PC 档案，`_stock`/`_issue` 执行动作。 |
| 6 | `agent/custom/utils/SuperstringQte.py` | 共享配置校验、三态观测和 QteState；安卓坐标与 PC 键码不进入共享决策。 |

源码包的 `assets/resource/`、`assets/tasks/` 安装后对应 `resource/`、`tasks/`。查代码时以文件和符号为准，原文固定提交的行号不用于当前合并版。源代码补丁中的 CustomFile.py 不能整份替换当前安装文件。

原「切人」普通战斗会按固定键表包含的 1/2 发输入，不证明看到了 QTE。新增模式未标定时只调用原「不切人」的 T/Q/E/F/J 动作。两种现象需要分别观察。
''',
'02_QTE系统设计方案.md': '''
## PC 合并更新：共用策略，分别适配观测与输入

| 接口 | 安卓/MuMu | 原生 PC |
|---|---|---|
| 入口回调 | SuperstringCombat.run | DesktopSuperstringQte.run |
| 专用配置 | `agent/custom/profiles/superstring/teams/default.json` 的 qte | `agent/custom/profiles/superstring/desktop_qte.json` 的 qte |
| 标定模板 | `resource/base/image/` | `resource/resource_win32/image/` |
| 普通出招 | 角色、队伍档案的触点和冷却 | 原 PC「不切人」节点的一次 ClickKey 动作 |
| QTE 输入 | `_click` 触摸 switch_1/switch_2 坐标 | `run_action` 执行独立 ClickKey 49 或 50 |
| 共用逻辑 | QteConfig、validate_nodes、observe、QteState | 同一实现，PC 不改共享策略 |

PC 回调也必须用刚请求的同一张帧复核 HUD、READY/CLEAR/UNKNOWN 和独立确认。它另记录 last_observation，超过允许帧年龄的回调间隔会打断连续计数，避免过场前一帧和过场后一帧被拼成连续 READY；已消费提示的锁仍保留。状态按 task_id 隔离，最多保留 64 个任务。

一次 PC 回调最多调用一次动作接口：普通出招、单槽切人或等待三选一。普通 ClickKey 动作本身含 T/Q/E/F/J 多个键；这个约束不是“每回调只产生一个键值”。切人动作必须严格匹配单键 49/50；不存在或被改为 Click 时不能执行该切人动作。动作投递失败后不在同回调追加普通攻击。

`context.run_action(旧节点名)` 只执行该节点动作，不继续它的 next；`run_task` 会启动旧任务流程，可能把循环控制权交给旧战斗。这里不做这种替换。PC 新节点的外层 next 继续负责死亡、结算、动画与下一轮调度。

PC 和安卓均只在实际收到 1280×720 的帧时评估 QTE。PC 遇到未标定、缺节点、非该尺寸的有效战斗帧时回到普通不切人动作；停止、无图、HUD 未命中、帧已陈旧时不发输入。1600×900 的游戏设置只能说明比例，不能代替 Maa 帧尺寸。

当前两个平台都默认禁用。PC 的标定节点必须使用 `超弦空间-PC-QTE-本地标定-` 前缀；四个 READY/CLEAR 模板独立存在且落在 PC 素材目录，独立确认模板另算。`click_submitted`、提示熄灭、超时仍不等于游戏已换人。
''',
'03_代码修改记录.md': '''
## PC 合并更新：0710687 增量与本机适配

本次在已合并 c3cb5c3 的安装目录上接入 `PC增量补丁.patch`（提交 `07106872d986ce9ab1367ca4ddfbdd687f7526ed`），没有再次叠加完整补丁。

| 安装路径 | 合并内容 |
|---|---|
| `agent/custom/action/DesktopSuperstringQte.py` | 新增 PC 适配器；请求新帧、PC HUD 门控、共享 QTE 策略、原生键盘动作和回调间断处理。 |
| `agent/CustomFile.py` | 仅增加 PC 类导入与 resource.custom_action 注册。移除新增两个 AST 节点后，与合并前 AST 一致。 |
| `agent/custom/profiles/superstring/desktop_qte.json` | 独立 PC 档案，qte.enabled=false。 |
| `resource/resource_win32/pipeline/周期性任务/超弦空间/PC-QTE.json` | PC 战中 Custom 节点和单键 49/50 节点。 |
| `tasks/周期性/超弦空间.json` | 只新增第三个 case，原两个 case 和默认项经测试保留。 |
| `docs/qte-calibration-pc/` | 三个标定说明/示例文件，示例节点禁用、ROI 占位无效，不放入生产资源。 |
| `tests/test_desktop_superstring_qte.py` | 新增 14 项；本地调整 RESOURCE/TASK_ROOT 探测，支持源码 assets 布局与安装后的直接目录布局。 |

本次沿用安装目录的 resource 注册 API，没有把原源码快照的 AgentServer 注册文件整份覆盖。新增注册已通过真实 Resource 装饰器执行检查；这不等于已启动 GUI 内嵌 Agent 并连游戏。

原安卓执行器、共享 SuperstringQte、默认队伍 JSON 均逐文件核对 SHA-256 保持一致。用户配置、mab.exe、框架 DLL、其他资源不在本次写回范围。七份学习文档已增加 PC 对照；原 PC 交付的说明另放 `PC接入说明/` 作为来源材料。

原件、基线与合并后哈希、本次日志和合并脚本保存在 `development-notes/pc-qte-merge-20261218-v1/`。恢复时应按 manifest.json 处理本次覆盖和新增的文件，不能只还原任务 case 而遗留不一致的注册入口。
''',
'04_功能测试报告.md': '''
## PC 合并更新：本次 Windows 安装目录验证

本节是本次合并的实际结果；上文 Linux 34/34、全仓基线对照仍是前阶段的历史记录。PC 交付材料中的 Linux 48/48 也不计入本次 Windows 结果。

| 验证范围 | 本次结果 | 能说明什么 |
|---|---|---|
| 新 PC 回调测试 | 12/12 通过 | 无素材回退、HUD/停机、过期帧、1280×720 限制、槽位优先与防重复、长间断、失败与坏动作节点。 |
| 新 PC 原生资源/动作测试 | 2/2 通过 | 实际 base 和四种 Win32 叠加组合加载；默认与旧 case 保留；真实模板匹配与动作接口向内存键盘输出 T/Q/E/F/J、49、50。 |
| 前阶段 Android/QTE 文件 | 25 项中 23 通过、2 跳过 | 仍验证原安卓回调和合成帧原生识别，没有更改原实现。 |
| 合计 | **39 项：37 通过、2 跳过，0 失败/错误** | 只覆盖上述两个可用测试文件，未宣称全仓或游戏验证通过。 |
| 本地适配检查 | 通过 | 真实 Resource 执行新增注册；PC 配置默认关闭；旧注册 AST、安卓代码和配置哈希保持一致。 |

环境为 Windows、Python 3.12.16、MaaFw Python 绑定 5.16.1，显式加载当前安装包 `maafw/MaaFramework.dll`，版本 v5.16.1；测试依赖放在独立环境，未替换程序 DLL。两项跳过分别是：发行目录缺源码 tools/install.py，无法跑源码打包测试；Windows 当前不能创建符号链接，该路径校验项的坏路径/坏图/超尺寸部分已执行。

本次未重新取得 `test_superstring_integration.py`，未把交付记录中的旧 9 项算作本次重跑。未启动 Win32 游戏、PrintWindow/Seize 联机控制或 GUI 内嵌 Agent，未测真实画面的漏检、误检、延迟及换人成功率。

证据：`development-notes/pc-qte-merge-20261218-v1/windows-validation.log`、`validation-summary.json`、`installed-smoke.log`。其中测试日志明确打印 DLL 和测试根路径；内存控制器不会向设备发按键。

在配置好对应 MaaFw 绑定、numpy、Pillow、json-with-comments 的 Python 环境中，从程序根目录可直接复现 PC 专项：

```powershell
python -m unittest discover -s tests -p 'test_desktop_superstring_qte.py' -v
```

Android 原文件若直接完整 discover，会碰到需要源码安装工具的用例。本次 runner 仅对此项显式标记跳过，路径校验项按测试自身的平台能力判断跳过，未删除或改写断言。runner 与来源日志均归档保存。
''',
'05_系统架构学习手册.md': '''
## PC 对照走读：从同一策略到另一套入口和输入

先在当前安装目录打开 `tasks/周期性/超弦空间.json`，找选项键 `超限空间战斗逻辑`。它属于桌面端「超弦空间(深渊)」，与前文章节里的安卓「超弦空间new」分别接入。新增第三项才选择 PC QTE 回调；原默认依旧是普通切人模式。

```mermaid
flowchart TD
  UI["桌面端：选择 PC QTE 自动切人"] --> CASE["case.pipeline_override：替换战斗处理入口"]
  CASE --> NODE["Win32 资源：超弦空间-PC-QTE-战中"]
  NODE --> CB["DesktopSuperstringQte.run"]
  CB --> FRAME["请求新帧并复核 PC 战中模板"]
  PROFILE["desktop_qte.json：默认关闭"] --> CB
  FRAME --> POLICY["observe + 共享 QteState"]
  POLICY --> CHOICE{"本次意图"}
  CHOICE -->|普通出招| STOCK["run_action：旧不切人节点的一次动作"]
  CHOICE -->|等待反馈| WAIT["不发输入，返回外层调度"]
  CHOICE -->|槽1或槽2| KEY["run_action：独立 ClickKey 49 或 50"]
  STOCK --> OUT["回到 Pipeline 的 next"]
  WAIT --> OUT
  KEY --> OUT
```

沿调用链逐个回答“这一步新增了什么证据”：

1. `_state(task_id)` 取本任务的 QteState，没有任务 ID 时不启用 QTE；容量限制避免任务长期堆积。
2. `post_screencap().wait().get()` 后，`recognition_hit(context, STOCK, frame)` 复核 PC 战中模板。外层门控命中过不代表新帧仍在战斗，安卓 HUD 名称也不能移到这里替代。
3. `_load` 读 PC 专用 JSON，校验节点名前缀；`validate_nodes` 查固定 ROI、模板独立性、可读性和目录范围。PC image 根是 `resource/resource_win32/image`，共享校验器虽然有历史错误消息提到 base/image，实际约束的是调用方传入的这个根目录。
4. `observe` 将同帧的直接 READY/CLEAR 证据归成三态。`QteState.step` 只给意图，不自己调用控制器。每次亮灯消费后两个槽都重新锁定，重排头像不能当作另一人刚亮。
5. `_keys_match` 核实输出节点动作类型和完整键表。QTE 只能为单键 49/50；`_issue` 执行一次动作，`dispatched` 记录回执与后续确认资格。回执最多证明动作接口返回成功。

可在 `run`、`_stock`、`_issue` 和共享 `QteState.step/dispatched/gap` 依次设置断点。先保持配置关闭，核对每轮仅一次普通动作；再跟读模拟测试给出的 READY/CLEAR 序列，不拿合成随机纹理作真实游戏素材。

### 为什么不能把安卓实现复制过去改坐标？

| 观察点 | 安卓路径 | PC 路径 |
|---|---|---|
| 角色与队伍出招表 | 读取 roles/teams；有独立冷却、索引和可选固定 rotation | 不读取这些出招表；复用旧不切人节点的 T/Q/E/F/J |
| 切人出口 | 触摸坐标、post_click | Win32 虚拟键 49/50、run_action |
| 模板与 HUD | base 的安卓画面 | PC HUD 和独立 Win32 标定目录 |
| 控制权 | Python 返回给自己的战斗循环 | Python 只调用旧节点动作，外层新 Pipeline 保持 next 调度权 |
| 共用部分 | 三态观测、状态、反馈与配置契约 | 同一份 SuperstringQte，不按平台复制状态机 |

`run_action(STOCK)` 中的节点有旧 next，但接口只执行动作；改成 `run_task(STOCK)` 会进入旧循环，可能破坏新模式对每回调输入的控制。一次普通动作可包含五个键，不能把“一次动作调用”写成“只按一个键”。

### 尺寸、亮灯和换人是三个分别要验证的问题

游戏设为 1600×900，只能推算默认短边 720 时可能得到 1280×720。要用 Maa 实际输出的整帧确认网格；DPI、边框、黑边、后端都可能影响捕获。当前回调收到其他尺寸时不做 QTE，普通出招仍可继续。数字键无需按分辨率缩放，但 READY/CLEAR 的 ROI 和模板需要与识别帧一致。

两槽素材必须分别收集：仅槽 1 QTE、仅槽 2 QTE、两槽都未触发且包含普通冷却完成的整帧。白边、普通冷却转好与真正 QTE 不能只凭名称混同。原 PC 材料提到的局部图并未随当前补丁提供完整可用标定，不能据此开启功能。具体文件操作见 [PC 标定说明](../docs/qte-calibration-pc/README.md)。

最后用独立画面观察前台角色变化，才能把换人确认与点击回执分开。没有确认节点时，提示消退记为 cue_cleared_unconfirmed；超时恢复普通出招记为 timeout_unconfirmed。过场导致回调长间断时，last_observation 还会打断连续帧计数，防止跨场景拼接亮灯证据。

### 把测试结果读成它实际证明的事

本次 Windows 使用安装包自带 5.16.1 DLL：PC 14/14，连同安卓测试为 37 通过、2 跳过。原生测试用真实资源、模板匹配和动作接口，却把图像与按键接收端换成内存对象，因此能证明分流、键值和回调契约，不能证明键已送到游戏或游戏确实换人。来源文档的 Linux 48/48 是另一个环境的记录。

建议先读 [PC 接入学习记录](PC接入说明/03_PC接入学习记录.md)，再做 [07 的 PC 自测题](07_学习路线与自测题.md)。若当前只使用 PC，可以从本章回读第二至第五站的共享状态机部分，再查 01 中的两个任务入口对照。
''',
'06_开发过程学习记录.md': '''
## PC 接入与本地合并：让每个判断都有证据

| 阶段问题 | 本次证据 | 得到的决定 |
|---|---|---|
| 需要完整补丁还是增量？ | 当前已有 SuperstringCombat QTE 和共享 SuperstringQte，PC 增量以 c3cb5c3 为父版本 | 只合并 PC 增量，避免重复套安卓修改。 |
| 源码文件能直接复制进发行目录吗？ | 补丁路径带 assets；当前 tasks/resource 已在根目录；CustomFile 使用 resource 装饰器 | 映射安装路径，保留旧注册，只增 PC 注册；修改新增测试的路径探测。 |
| 上游测试版本是否等于本机版本？ | DLL 读取到 v5.16.1，来源报告使用 6.0.0 | 用匹配的 5.16.1 Python 绑定显式加载本机 DLL 验证；不替换程序框架。 |
| 新 PC 路径会误进安卓点击吗？ | 回调测试断言 post_click/run_task 未调用；原生内存键盘收到 49 或 50 | 继续保持 PC 专用输入节点与标定前缀，复用策略而不复用触点。 |
| 原选项和安卓功能有无变化？ | 真实 Resource 四种叠加验证旧 case/default；安卓三个文件 SHA-256 一致 | 保留原默认和两种旧 PC 模式，PC 新功能独立选择。 |
| 什么还不能说通过？ | 没有实机整帧、游戏控制和阈值标定；无源码打包工具 | 结果限定为本次 39 项中的 37 通过、2 跳过；真实识别保持关闭。 |

本次没有改造 GUI 或主动按游戏键来试错。先在临时副本合并、跑真实框架配合内存控制器，再备份原件、逐文件写回和校验哈希。文档更新把原历史证据与当前 Windows 结果分开，不将 Linux 48/48 当作本机复现。

学习时可重新做一个决策记录：假如有人建议“在旧 qte1 节点上直接加匹配”，先查纯 base 与 Win32 叠加后该节点的动作类型，再问新任务是否依赖同名覆盖。当前独立节点让动作语义与键值能逐项验证，减少跨平台误用。

下一阶段仍是收集同一 PC 截图设置下的两槽 READY/CLEAR 整帧和换人前后录像，分开标定集与验证集，再决定是否启用。没有这些输入就不填写准确率、漏检率或小于某毫秒的响应承诺。
''',
'07_学习路线与自测题.md': '''
## PC 扩展路线：从入口到一次按键（约 40 分钟）

1. 用 5 分钟读 `tasks/周期性/超弦空间.json` 的 controller、超限空间战斗逻辑三个 case 与 default_case；再对照安卓 `超弦空间new.json`，写出两条互不串用的入口。
2. 用 10 分钟跟读 Win32 的 `PC-QTE.json → DesktopSuperstringQte.run → _stock/_issue`，指出每次重新截图、HUD 复核、帧年龄和长间断检查的位置。
3. 用 10 分钟比较 PC 的 desktop_qte.json 与安卓 teams/default.json，沿 QteState.step/dispatched/gap 跟两槽 READY、UNKNOWN、CLEAR 序列。记录“观测”“派发”“确认”三个事件。
4. 用 15 分钟读 `tests/test_desktop_superstring_qte.py`，先手算下列结果，再运行 PC 专项。需要对应 MaaFw 绑定、numpy、Pillow、json-with-comments；当前安装包 DLL 为 5.16.1，避免与 6.0.0 绑定混用。

```powershell
# 在程序根目录、已配置匹配依赖的 Python 环境中
python -m unittest discover -s tests -p 'test_desktop_superstring_qte.py' -v
```

| 自测问题 | 核对答案与代码位置 |
|---|---|
| 默认选择会不会自动进入新 QTE？ | 不会，default_case 仍是旧“切人的通用战斗逻辑”；要选第三项，且 PC 配置仍默认关闭。 |
| 选新模式但无标定，按什么键？ | 有效新鲜战斗帧调用 STOCK 一次，键表为 T/Q/E/F/J；不凭猜测按 1/2。看 `_load`、`_stock`。 |
| 游戏设置 1600×900，回调也收到同尺寸，两槽 READY，会怎样？ | 不评估 QTE，保留普通出招。尺寸来自实际帧 shape，不来自游戏设置名称。 |
| 两槽同亮，下一拍可立即补槽2吗？ | 连续 READY 达标时选槽1；派发后两槽重新锁定，各自出现明确连续 CLEAR 才能再触发。 |
| 回调间隔 750 ms 后又 READY，能拼前一帧计数吗？ | 不能；默认有效期 500 ms 下会 gap，清连续计数、取消等待并保留已消费锁。看 last_observation。 |
| 按1节点被改成触摸 Click，是否仍执行？ | 不执行该切人节点；类型/键表校验失败可回普通出招。看 `_keys_match` 和 invalid_key_node。 |
| run_action(STOCK) 与 run_task(STOCK) 有何不同？ | 前者只执行动作；后者会进入任务和旧 next 循环，本实现不使用后者。 |
| 一回调最多一次动作，是否最多一个键值？ | 不是。普通动作含五键；只有 QTE 切人动作限定单键 49/50。 |
| 内存键盘收到49，能说游戏已换人吗？ | 不能，只证明接口路径和键值；需要独立后续画面证明前台变化。 |
| 为什么本机用 resource 注册而来源源码写 AgentServer？ | 安装目录已有 resource 注册方式，本次沿用并用真实 Resource 验证新增装饰器；这不等于 GUI Agent 联机验证。 |
| 本次为什么是37通过2跳过，不是来源48/48？ | 可用测试为 PC14 和安卓QTE25；缺原旧9项文件，且源码打包、符号链接两项跳过。不同环境的结果分别报告。 |

最后画一条 PC 调用链，给每个箭头写“配置覆盖”“注册派发”“识别”“意图”“执行”中的一种。再写出三个实际文件位置：PC profile、PC template 根、PC Pipeline 根。能把它们与安卓文件分清，再开始真图标定。阅读 [PC 接入学习记录](PC接入说明/03_PC接入学习记录.md) 和 [标定说明](../docs/qte-calibration-pc/README.md) 作为下一步。
'''
}

for name, section in sections.items():
    path = DOCS / name
    old = path.read_text(encoding='utf-8')
    heading, rest = old.split('\n', 1)
    notice = ('\n> 2026-12-18 PC 合并更新：本页原章节保留安卓阶段的基线与历史记录；'
              '新增桌面端入口、安装路径与本机验证见页末 PC 扩展章节。'
              '两平台的学习顺序见 [学习导航](00_学习导航.md)。\n')
    if name == '05_系统架构学习手册.md':
        rest = rest.replace('**本手册范围**：MuMu/安卓控制器下的“周期性 → 超弦空间new”，不是往世乐土，也不是桌面端所有战斗。',
                            '**本手册范围**：前文按 MuMu/安卓“周期性 → 超弦空间new”基线展开；新增“PC 对照走读”章覆盖原生桌面端深渊 QTE。两者共用观测与状态机，入口、标定和输入分别处理。')
    path.write_text(heading + '\n' + notice + rest.rstrip() + '\n\n' + section.strip() + '\n', encoding='utf-8')

navigation = '''# 当前安装版学习导航：安卓与原生 PC QTE

更新：2026-12-18。当前程序包含前阶段安卓 QTE，以及新增 PC 增量 0710687。两个配置都默认关闭，真实游戏尚未标定。

如果你主要使用原生 PC，先读 [05 的 PC 对照走读](05_系统架构学习手册.md)，再读 [PC 接入学习记录](PC接入说明/03_PC接入学习记录.md)，跟 [07 自测题](07_学习路线与自测题.md) 走入口、回调和键盘动作。安卓学习仍从 05 的第一站起步。

| 文档 | 当前用途 |
|---|---|
| [01 源码架构分析](01_源码架构分析.md) | 安卓基线入口与新增 PC 调用链、源码/安装目录对应关系。 |
| [02 QTE 设计方案](02_QTE系统设计方案.md) | 共享三态策略与两平台适配、一次动作的边界。 |
| [03 修改记录](03_代码修改记录.md) | 两阶段改动、安装目录的 resource 注册适配、文件保留情况。 |
| [04 测试报告](04_功能测试报告.md) | 历史证据与本次 Windows 37通过2跳过的范围、复现方式。 |
| [05 架构学习手册](05_系统架构学习手册.md) | 安卓基础、共享状态机、PC 对照图和逐函数跟读。 |
| [06 过程学习记录](06_开发过程学习记录.md) | 怎样用现有代码、版本和测试证据做合并决定。 |
| [07 路线与自测](07_学习路线与自测题.md) | 安卓路线与新增 PC 40分钟走读、11个核对问题。 |

实际使用入口：桌面端 → 周期性 → 超弦空间(深渊) → 战斗逻辑 → PC QTE 自动切人（需标定）。原默认的“切人的通用战斗逻辑”按原键表切人，不能视作新 QTE 识别生效。

PC 档案是 `agent/custom/profiles/superstring/desktop_qte.json`；安卓是 `agent/custom/profiles/superstring/teams/default.json`。分别参照 [PC 标定](../docs/qte-calibration-pc/README.md) 和 [安卓标定](../docs/qte-calibration/README.md)，不要互换模板或把冷却完成当 QTE。

本文档目录位于程序根下。原源码文档里的 assets/resource、assets/tasks 安装后分别为 resource、tasks；源文件行号和 Linux 结果只适用于其对应版本。原交付材料归入 PC接入说明；本次合并、备份与日志见程序根 [QTE合并说明](../QTE合并说明.md)。
'''
(DOCS / '00_学习导航.md').write_text(navigation, encoding='utf-8')
pc_docs = DOCS / 'PC接入说明'
pc_docs.mkdir()
for path in SOURCE.glob('*.md'):
    original = path.read_text(encoding='utf-8')
    heading, rest = original.split('\n', 1)
    note = ('\n> 来源材料保留版：以下源码路径、提交号和 Linux 测试结果描述原交付环境。'
            '当前 Windows 安装版的路径映射、注册适配及 37通过2跳过结果见 '
            '[学习导航](../00_学习导航.md) 和 [本次测试报告](../04_功能测试报告.md)。\n')
    (pc_docs / path.name).write_text(heading + '\n' + note + rest, encoding='utf-8')

print('Updated all seven learning documents, navigation, and four PC reference documents.')
