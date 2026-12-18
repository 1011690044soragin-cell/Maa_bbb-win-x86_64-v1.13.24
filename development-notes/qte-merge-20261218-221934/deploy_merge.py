import ast
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

STAGE = Path(__file__).resolve().parent
SOURCE = STAGE.parent
TARGET = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24')
STAMP = STAGE.name.removeprefix('qte-merge-')
AUDIT = TARGET / 'development-notes' / f'qte-merge-{STAMP}'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rotation(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return ast.dump(next(n for n in ast.walk(tree)
                         if isinstance(n, ast.FunctionDef) and n.name == '_run_rotation'))


combat = Path('agent/custom/action/SuperstringCombat.py')
team = Path('agent/custom/profiles/superstring/teams/default.json')
assert digest(TARGET / combat) == '2a4e301d3f4999edd9d573d55bd5b31e317dea5ad766b0fe92cae82c5bc145b1'
assert rotation(TARGET / combat) == rotation(STAGE / combat)
old_team = json.loads((TARGET / team).read_text(encoding='utf-8'))
new_team = json.loads((STAGE / team).read_text(encoding='utf-8'))
assert new_team.pop('qte') == {'enabled': False}
assert old_team == new_team

files = [combat, team, Path('agent/custom/utils/SuperstringQte.py'),
         Path('tests/test_superstring_qte.py')]
files.extend(p.relative_to(STAGE) for p in sorted((STAGE / 'docs/qte-calibration').glob('*')))
copies = [(STAGE / relative, relative) for relative in files]
copies.extend((p, Path('交付文档') / p.name) for p in sorted((SOURCE / '交付文档').glob('*.md')))
copies.append((SOURCE / '交付说明.md', Path('交付文档/00_原始交付说明.md')))
assert len(list((SOURCE / '交付文档').glob('*.md'))) == 7
report_path = TARGET / 'QTE合并说明.md'
assert not report_path.exists()
assert not AUDIT.exists()
for _, relative in copies:
    if (TARGET / relative).exists() and relative not in (combat, team):
        raise RuntimeError(f'Unexpected existing file: {relative}')

AUDIT.mkdir(parents=True)
records = []
for source, relative in copies:
    destination = TARGET / relative
    record = {'path': relative.as_posix(), 'existed': destination.exists(),
              'merged_sha256': digest(source)}
    if destination.exists():
        record['original_sha256'] = digest(destination)
        backup = AUDIT / 'backup' / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destination, backup)
    records.append(record)

manifest = {'target': str(TARGET), 'time': datetime.now().isoformat(),
            'files': records, 'validation': {'passed': 23, 'skipped': 2,
            'framework_dll': str(TARGET / 'maafw/MaaFramework.dll'),
            'framework_version': '5.16.1', 'python_binding': 'maafw==5.16.1'}}
(AUDIT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
for source, relative in copies:
    destination = TARGET / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
for record in records:
    assert digest(TARGET / record['path']) == record['merged_sha256']
shutil.copytree(SOURCE / 'qa', AUDIT / 'original-qa')
for name in ('validation.log', 'validation-bundled.log', 'validation-bundled-5.16.1.log', 'deploy_merge.py'):
    shutil.copy2(STAGE / name, AUDIT / name)
shutil.copy2(SOURCE / 'feature-qte-auto-switch.patch', AUDIT / 'feature-qte-auto-switch.patch')

report = f'''# QTE 补丁合并记录

合并时间：{datetime.now().isoformat(timespec='seconds')}。

目标：`{TARGET}`。内层同名目录未修改。原补丁的两个提交均已合并，未更换可执行文件、框架 DLL 或用户设置。

- `agent/custom/action/SuperstringCombat.py`：接入可选 QTE 检查，原 `_run_rotation` 经 AST 比较完全一致。
- `agent/custom/profiles/superstring/teams/default.json`：只添加 `qte.enabled=false`，其余队伍设置逐项核对一致。
- 新增 `agent/custom/utils/SuperstringQte.py`、`docs/qte-calibration/` 的三个文件、`tests/test_superstring_qte.py`。
- 七份原始文档位于 `交付文档/01_...` 至 `07_...`；原交付说明保存为 `交付文档/00_原始交付说明.md`。

QTE 仍默认关闭。缺少真实游戏模板与实机标定数据，合并不代表已经启用实战自动 QTE。启用步骤见 [标定说明](docs/qte-calibration/README.md)。同时配置固定 rotation 时优先保留固定轮转。

## 本次验证

Windows、Python 3.12.16。先用 MaaFw 6.0.0 独立环境运行 25 项：23 通过、2 跳过。确认安装包自带 MaaFramework 为 5.16.1 后，使用对应 Python 绑定 5.16.1 并显式加载目标安装目录的 `maafw/MaaFramework.dll` 重跑，结果同为 **23 通过、2 跳过**，包括原生识别合成帧测试。

跳过项：源码打包测试需要发行包中不存在的 `tools/install.py`；路径校验测试因当前 Windows 不能创建符号链接而跳过该项，其余坏路径、坏图、超尺寸检查已经执行。未运行游戏或连接设备，未做全仓回归。

`validation-bundled.log` 记录了探测时以 6.0.0 绑定加载 5.16.1 DLL 的版本不匹配错误；随后改用匹配绑定验证通过，最终结果见 `validation-bundled-5.16.1.log`。安装包本身没有安装或替换依赖。

原交付文档中的 Linux、34/34 等结果是此前源码环境的记录；本次 Windows 合并结果以本说明为准。原交付说明提到的 `Maa_bbb源码/` 不在当前补丁包内。

## 备份与核对

备份、文件哈希清单、本次测试日志、原补丁及原始 QA 位于：

`development-notes/qte-merge-{STAMP}/`

两个被修改文件的原件按原相对路径放在上述目录的 `backup/` 内。需要恢复原战斗行为时，退出程序，将这两个原件复制回主目录同一位置。其余新增文件记录在 `manifest.json`。本次文档复制及代码文件已逐个校验 SHA-256。
'''
report_path.write_text(report, encoding='utf-8')
print(json.dumps({'merged_files': len(records), 'backed_up_files': sum(r['existed'] for r in records),
                  'report': str(report_path), 'audit': str(AUDIT)}, ensure_ascii=False))
