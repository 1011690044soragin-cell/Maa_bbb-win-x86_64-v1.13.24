import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

WORK = Path(__file__).resolve().parent
STAGE = WORK / 'staging'
WORKSPACE = WORK.parent
TARGET = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24')
SOURCE = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb_v1.13.24_PC_QTE_补丁与说明')
AUDIT = TARGET / 'development-notes/pc-qte-merge-20261218-v1'
baseline = json.loads((WORK / 'baseline.json').read_text(encoding='utf-8'))
summary = json.loads((WORK / 'validation-summary.json').read_text(encoding='utf-8'))
assert summary['passed'] == 37 and summary['skipped'] == 2 and summary['registration_check']

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

for relative in ('agent/custom/action/SuperstringCombat.py', 'agent/custom/utils/SuperstringQte.py',
                 'agent/custom/profiles/superstring/teams/default.json'):
    assert sha(TARGET / relative) == baseline[relative]

report = f'''# QTE 合并说明：当前安卓与 PC 安装版

更新时间：{datetime.now().isoformat(timespec='seconds')}。

目标：`{TARGET}`。此前安卓 QTE 已合并；本次使用 PC 增量补丁 0710687，新增原生 Windows 超弦空间 QTE 模式。PC 与安卓均默认关闭真实 QTE 识别，未更换 mab.exe、框架 DLL 或用户设置。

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
'''
(STAGE / 'QTE合并说明.md').write_text(report, encoding='utf-8')

runtime_paths = [Path('agent/CustomFile.py'), Path('agent/custom/action/DesktopSuperstringQte.py'),
                 Path('agent/custom/profiles/superstring/desktop_qte.json'),
                 Path('resource/resource_win32/pipeline/周期性任务/超弦空间/PC-QTE.json'),
                 Path('tasks/周期性/超弦空间.json'), Path('tests/test_desktop_superstring_qte.py')]
runtime_paths += [p.relative_to(STAGE) for p in (STAGE / 'docs/qte-calibration-pc').iterdir()]
runtime_paths += [p.relative_to(STAGE) for p in (STAGE / '交付文档').rglob('*.md')
                  if p.name != '00_原始交付说明.md']
runtime_paths += [Path('QTE合并说明.md')]
copies = []
for relative in sorted(runtime_paths):
    stage_relative = Path('assets') / relative if relative.parts[0] in ('resource', 'tasks') else relative
    copies.append(('installation', TARGET, relative, STAGE / stage_relative))
for p in sorted((STAGE / '交付文档').rglob('*.md')):
    if p.name != '00_原始交付说明.md':
        copies.append(('workspace', WORKSPACE, p.relative_to(STAGE), p))
for p in sorted((STAGE / 'docs').rglob('*')):
    if p.is_file() and p.relative_to(STAGE).parts[1] in ('qte-calibration', 'qte-calibration-pc'):
        copies.append(('workspace', WORKSPACE, p.relative_to(STAGE), p))
copies.append(('workspace', WORKSPACE, Path('QTE合并说明.md'), STAGE / 'QTE合并说明.md'))

# Validate local Markdown links in every updated document, using the staged
# filesystem for both installation and workspace copies.
for p in [STAGE / 'QTE合并说明.md', *(STAGE / '交付文档').rglob('*.md')]:
    if p.name == '00_原始交付说明.md':
        continue
    content = p.read_text(encoding='utf-8')
    # Historical links remain as delivered; all links into new navigation,
    # PC references and calibration documentation must resolve now.
    for link in re.findall(r'\]\(([^)]+)\)', content):
        if any(x in link for x in ('00_学习导航', 'PC接入说明/', 'qte-calibration-pc', 'QTE合并说明')):
            assert (p.parent / link.split('#')[0]).resolve().is_file(), (p, link)

manifest = {'target': str(TARGET), 'workspace': str(WORKSPACE),
            'time': datetime.now().isoformat(), 'validation': summary, 'files': []}
for scope, root, relative, source in copies:
    destination = root / relative
    record = {'scope': scope, 'path': relative.as_posix(), 'existed': destination.exists(),
              'merged_sha256': sha(source)}
    if destination.exists():
        if scope == 'installation':
            assert sha(destination) == baseline[relative.as_posix()], f'Concurrent change: {destination}'
        elif relative.parts[0] == '交付文档':
            assert sha(destination) == baseline[relative.as_posix()], f'Workspace edits: {destination}'
        record['original_sha256'] = sha(destination)
        backup = AUDIT / 'backup' / scope / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destination, backup)
    manifest['files'].append(record)
(AUDIT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
shutil.copytree(SOURCE, AUDIT / 'original-pc-delivery')
for name in ('prepare.py', 'update_docs.py', 'run_validation.py', 'deploy.py', 'baseline.json',
             'patch-application.log', 'windows-validation.log', 'validation-summary.json'):
    shutil.copy2(WORK / name, AUDIT / name)

completed = []
try:
    for scope, root, relative, source in copies:
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + '.pc-qte-merge.tmp')
        assert not temporary.exists()
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
        completed.append((scope, root, relative))
    for record, (_, root, relative, _) in zip(manifest['files'], copies):
        assert sha(root / relative) == record['merged_sha256']

    # Test only imports/paths in the actual installation, in a fresh isolated
    # interpreter; no Agent startup and no controller or device input.
    smoke = '''import ast,json,sys
from pathlib import Path
root=Path(sys.argv[1]); sys.path.insert(0,str(root))
from agent.custom.action.DesktopSuperstringQte import DesktopSuperstringQte, PROJECT_ROOT
from agent.custom.action.SuperstringCombat import SuperstringCombat
assert PROJECT_ROOT==root
assert DesktopSuperstringQte._load() is None
assert DesktopSuperstringQte._image_root()==root/'resource/resource_win32/image'
assert SuperstringCombat()._load({})[1]['qte']=={'enabled':False}
test=root/'tests/test_desktop_superstring_qte.py'
ns={'__file__':str(test),'__name__':'installed_pc_test_smoke'}
exec(compile(test.read_text(encoding='utf-8'),str(test),'exec'),ns)
assert ns['RESOURCE']==root/'resource' and ns['TASK_ROOT']==root/'tasks'
assert ns['CASE_CONFIG']['option'][ns['OPTION']]['cases'][2]['name']==ns['NEW_CASE']
print('PASS: installed imports, runtime test paths, new case, both disabled profiles, and PC image root')
'''
    result = subprocess.run([sys.executable, '-I', '-B', '-c', smoke, str(TARGET)],
                            capture_output=True, text=True, encoding='utf-8', timeout=30)
    (AUDIT / 'installed-smoke.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    result.check_returncode()
except Exception:
    for scope, root, relative in reversed(completed):
        backup = AUDIT / 'backup' / scope / relative
        if backup.exists():
            shutil.copy2(backup, root / relative)
        else:
            (root / relative).unlink(missing_ok=True)
    raise

for relative in ('agent/custom/action/SuperstringCombat.py', 'agent/custom/utils/SuperstringQte.py',
                 'agent/custom/profiles/superstring/teams/default.json'):
    assert sha(TARGET / relative) == baseline[relative]
print(json.dumps({'installation_files': len(runtime_paths), 'workspace_files': len(copies)-len(runtime_paths),
                  'backups': sum(r['existed'] for r in manifest['files']),
                  'audit': str(AUDIT), 'report': str(TARGET / 'QTE合并说明.md')}, ensure_ascii=False))
