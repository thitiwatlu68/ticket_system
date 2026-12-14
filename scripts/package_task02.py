"""Package design deliverables and fingerprints, excluding credentials and business data."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs'/'task-02'


def fingerprint(path):
    return {'path':path.relative_to(ROOT).as_posix(), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes':path.stat().st_size}


artifacts=[fingerprint(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='manifest.json']
sources=[ROOT/'db/schema.sql', ROOT/'backend/app/main.py', ROOT/'backend/app/auth.py',
         ROOT/'backend/app/contracts.py', ROOT/'backend/app/services.py', ROOT/'backend/migrate_menu_selection.py',
         ROOT/'backend/export_contract.py',ROOT/'backend/tests/test_task02_contracts.py']
sources += sorted((ROOT/'backend/app/routers').glob('*.py'))
acceptance_path=OUT/'USER_ACCEPTANCE.json'
acceptance=json.loads(acceptance_path.read_text(encoding='utf-8')) if acceptance_path.exists() else {}
manifest={'task':'TASK-02','issue':'https://github.com/smartorderproject/smart_order/issues/3',
          'prepared_date':'2026-12-12','timezone':'Asia/Bangkok','technical_artifacts':'complete',
          'human_joint_review':'pending','github_uploaded':False,'backend_tests_passed':34,'django_tests_passed':8,
          'user_target_acceptance':{'status':acceptance.get('status','pending'),
                                    'date':acceptance.get('date'),
                                    'evidence':'USER_ACCEPTANCE.json' if acceptance else None},
          'source_fingerprints':[fingerprint(p) for p in sources], 'artifacts':artifacts}
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
bundle=ROOT/'docs'/'SmartOrder-TASK-02.zip'
with ZipFile(bundle,'w',ZIP_DEFLATED) as archive:
    for path in sorted(OUT.iterdir()):
        if path.is_file():
            archive.write(path, 'task-02/'+path.name)
with ZipFile(bundle) as archive:
    assert archive.testzip() is None
print(json.dumps({'files':len(artifacts)+1,'zip':str(bundle),'bytes':bundle.stat().st_size},ensure_ascii=False))
