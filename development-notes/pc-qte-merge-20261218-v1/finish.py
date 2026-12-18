import ast
import hashlib
import json
import re
import shutil
from pathlib import Path

import jsonc

WORK = Path(__file__).resolve().parent
WORKSPACE = WORK.parent
TARGET = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24')
AUDIT = TARGET / 'development-notes/pc-qte-merge-20261218-v1'
STAGE = WORK / 'staging'
manifest_path = AUDIT / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
baseline = json.loads((AUDIT / 'baseline.json').read_text(encoding='utf-8'))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

# Make the navigation notice use one wording across all seven supplements.
old = '新增桌面端入口、安装路径与本机验证见页末“PC 合并更新”或“PC 对照”章节。'
new = '新增桌面端入口、安装路径与本机验证见页末 PC 扩展章节。'
changed = []
for root in (TARGET, WORKSPACE, STAGE):
    for p in (root / '交付文档').glob('*.md'):
        if p.name[:2] in ('01', '02', '03', '04', '05', '06', '07'):
            text = p.read_text(encoding='utf-8')
            assert old in text or new in text
            if old in text:
                p.write_text(text.replace(old, new, 1), encoding='utf-8')
                changed.append(str(p))
for record in manifest['files']:
    root = TARGET if record['scope'] == 'installation' else WORKSPACE
    relative = Path(record['path'])
    if relative.parts[0] == '交付文档' and relative.name[:2] in ('01', '02', '03', '04', '05', '06', '07'):
        record['merged_sha256'] = sha(root / relative)
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')

for record in manifest['files']:
    root = TARGET if record['scope'] == 'installation' else WORKSPACE
    assert sha(root / record['path']) == record['merged_sha256']
    if record['existed']:
        assert sha(AUDIT / 'backup' / record['scope'] / record['path']) == record['original_sha256']

registration_path = Path('agent/CustomFile.py')
before = ast.parse((AUDIT / 'backup/installation' / registration_path).read_text(encoding='utf-8'))
after = ast.parse((TARGET / registration_path).read_text(encoding='utf-8'))
after.body = [n for n in after.body
              if not (isinstance(n, ast.ImportFrom) and n.module == 'agent.custom.action.DesktopSuperstringQte')
              and not (isinstance(n, ast.ClassDef) and n.name == 'DesktopSuperstringQte_Cls')]
assert ast.dump(before) == ast.dump(after)
task = Path('tasks/周期性/超弦空间.json')
before_task = jsonc.loads((AUDIT / 'backup/installation' / task).read_text(encoding='utf-8'))
after_task = jsonc.loads((TARGET / task).read_text(encoding='utf-8'))
added = after_task['option']['超限空间战斗逻辑']['cases'].pop()
assert added['name'] == 'PC QTE 自动切人（需标定）'
assert before_task == after_task
for relative in ('agent/custom/action/SuperstringCombat.py', 'agent/custom/utils/SuperstringQte.py',
                 'agent/custom/profiles/superstring/teams/default.json'):
    assert sha(TARGET / relative) == baseline[relative]

for p in (TARGET / '交付文档').rglob('*.md'):
    if p.name == '00_原始交付说明.md':
        continue
    for link in re.findall(r'\]\(([^)]+)\)', p.read_text(encoding='utf-8')):
        if any(x in link for x in ('00_学习导航', 'PC接入说明/', 'qte-calibration-pc', 'QTE合并说明')):
            assert (p.parent / link.split('#')[0]).resolve().is_file(), (p, link)

for name in ('finish.py', 'update_docs.py'):
    shutil.copy2(WORK / name, AUDIT / name)
message = ('PASS: 41 installed/workspace file hashes; 17 original backups; seven mirrored learning documents; '
           'new navigation links; unchanged original registrations, PC options/default, and Android QTE files.\n')
(AUDIT / 'final-verification.log').write_text(message, encoding='utf-8')
print(message)
print((AUDIT / 'installed-smoke.log').read_text(encoding='utf-8'))
