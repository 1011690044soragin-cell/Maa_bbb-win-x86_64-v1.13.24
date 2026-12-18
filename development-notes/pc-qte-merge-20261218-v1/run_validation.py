import ast
import contextlib
import json
import os
import sys
import unittest
from pathlib import Path

WORK = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else WORK / 'staging'
TARGET = Path(r'C:\Users\Cucumber\Desktop\Maa_bbb-win-x86_64-v1.13.24')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
from maa.library import Library

dll_directory = os.add_dll_directory(str(TARGET / 'maafw'))
Library.open(TARGET / 'maafw')
with (WORK / 'windows-validation.log').open('w', encoding='utf-8') as log, \
        contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
    print('Python:', sys.version)
    print('MaaFramework:', Library.version())
    print('DLL:', Library.framework_libpath)
    print('Test root:', ROOT)
    import test_desktop_superstring_qte as pc
    import test_superstring_qte as android
    if not (ROOT / 'tools/install.py').exists():
        android.NativeTests.test_packaged_layout_and_real_role_team_options_offline = unittest.skip(
            'Runtime distribution has no source tools/install.py; source packaging test not applicable'
        )(android.NativeTests.test_packaged_layout_and_real_role_team_options_offline)
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(pc),
                               unittest.defaultTestLoader.loadTestsFromModule(android)])
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)

    # Exercise the new decorator through the same resource API as the existing
    # embedded registrations, without importing unrelated actions or starting an agent.
    resource = pc.Resource()
    source = ast.parse((ROOT / 'agent/CustomFile.py').read_text(encoding='utf-8'))
    registration = next(n for n in source.body if isinstance(n, ast.ClassDef)
                        and n.name == 'DesktopSuperstringQte_Cls')
    namespace = {'resource': resource, 'DesktopSuperstringQte': pc.DesktopSuperstringQte}
    exec(compile(ast.Module(body=[registration], type_ignores=[]), 'registration-check', 'exec'), namespace)
    assert issubclass(namespace['DesktopSuperstringQte_Cls'], pc.DesktopSuperstringQte)
    assert pc.DesktopSuperstringQte._load() is None
    print('PASS: real resource decorator registration and disabled PC profile')

summary = {'tests_run': result.testsRun, 'passed': result.testsRun - len(result.skipped)
           - len(result.failures) - len(result.errors), 'skipped': len(result.skipped),
           'failures': len(result.failures), 'errors': len(result.errors),
           'framework': Library.version(), 'registration_check': True,
           'skips': [{'test': str(test), 'reason': reason} for test, reason in result.skipped]}
(WORK / 'validation-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False))
sys.exit(not result.wasSuccessful())
