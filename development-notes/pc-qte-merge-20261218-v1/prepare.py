import ast
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

WORK = Path(__file__).resolve().parent
TARGET = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24')
SOURCE = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb_v1.13.24_PC_QTE_补丁与说明')
STAGE = WORK / 'staging'
AUDIT = TARGET / 'development-notes/pc-qte-merge-20261218-v1'
assert not STAGE.exists() and not AUDIT.exists()
STAGE.mkdir()
AUDIT.mkdir(parents=True)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

baseline = {}
for name in ('agent', 'tasks', 'resource', 'docs', 'tests', '交付文档'):
    source = TARGET / name
    destination = STAGE / ('assets' if name in ('tasks', 'resource') else '') / name
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns('__pycache__'))
for p in TARGET.rglob('*'):
    if not p.is_file():
        continue
    relative = p.relative_to(TARGET)
    if relative.parts[0] in ('agent', 'tasks', 'resource', 'docs', 'tests', '交付文档') or relative.name == 'QTE合并说明.md':
        if '__pycache__' not in relative.parts:
            baseline[relative.as_posix()] = sha(p)
(WORK / 'baseline.json').write_text(json.dumps(baseline, ensure_ascii=False, indent=2), encoding='utf-8')

patch = SOURCE / 'PC增量补丁.patch'
for args in (['--check', '--verbose'], []):
    result = subprocess.run(['git', '-C', str(STAGE), 'apply', *args,
                             '--exclude=agent/CustomFile.py', str(patch)], capture_output=True)
    with (WORK / 'patch-application.log').open('ab') as log:
        log.write(result.stdout + result.stderr)
    result.check_returncode()

registration = STAGE / 'agent/CustomFile.py'
text = registration.read_text(encoding='utf-8')
anchor = 'from agent.custom.action.SuperstringCombat import SuperstringCombat\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + 'from agent.custom.action.DesktopSuperstringQte import DesktopSuperstringQte\n')
anchor = '@resource.custom_action("Notice")'
assert text.count(anchor) == 1
text = text.replace(anchor, '@resource.custom_action("DesktopSuperstringQte")\n'
                    'class DesktopSuperstringQte_Cls(DesktopSuperstringQte):\n    pass\n\n\n' + anchor)
registration.write_text(text, encoding='utf-8')

# Retain every existing registration/import exactly in the AST.
before = ast.parse((TARGET / 'agent/CustomFile.py').read_text(encoding='utf-8'))
after = ast.parse(text)
after.body = [n for n in after.body
              if not (isinstance(n, ast.ImportFrom) and n.module == 'agent.custom.action.DesktopSuperstringQte')
              and not (isinstance(n, ast.ClassDef) and n.name == 'DesktopSuperstringQte_Cls')]
assert ast.dump(before) == ast.dump(after)

# Permit the delivered regression test to run directly in a runtime layout.
test_path = STAGE / 'tests/test_desktop_superstring_qte.py'
test = test_path.read_text(encoding='utf-8')
test = test.replace('RESOURCE = ROOT / "assets/resource"',
                    'RESOURCE = ROOT / "resource" if (ROOT / "resource").is_dir() else ROOT / "assets/resource"\n'
                    'TASK_ROOT = ROOT / "tasks" if (ROOT / "tasks").is_dir() else ROOT / "assets/tasks"')
test = test.replace('ROOT / "assets/tasks/周期性/超弦空间.json"', 'TASK_ROOT / "周期性/超弦空间.json"')
test_path.write_text(test, encoding='utf-8')

supplied = SOURCE / 'PC改动源码'
for p in supplied.rglob('*'):
    if p.is_file() and p.relative_to(supplied).as_posix() not in ('agent/CustomFile.py', 'tests/test_desktop_superstring_qte.py'):
        assert p.read_bytes().replace(b'\r\n', b'\n') == (STAGE / p.relative_to(supplied)).read_bytes().replace(b'\r\n', b'\n'), p
for relative in ('agent/custom/action/SuperstringCombat.py', 'agent/custom/utils/SuperstringQte.py',
                 'agent/custom/profiles/superstring/teams/default.json'):
    assert sha(STAGE / relative) == baseline[relative]
print('Staged PC increment; existing registrations and Android QTE unchanged.')
print(STAGE)
