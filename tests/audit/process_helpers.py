"""Launch isolated audit writers against one disposable file DB and shared key."""

import json
import os
import subprocess
import sys


def audit_workers(
    database, directory, tmp_path, *, moment, action, reason, user_id=None
):
    script = r"""
import os,sys,time,json
from pathlib import Path
from datetime import datetime
os.environ['DJANGO_SETTINGS_MODULE']='config.settings.test'
import config.settings.test as config
config.DATABASES['default']['NAME']=sys.argv[1]
config.DATABASES['default']['OPTIONS']['timeout']=5
config.AUDIT_INTEGRITY_DIR=sys.argv[2]
import django
django.setup()
from django.utils import timezone
from apps.audit.recorder import AuditContext,request_context,record_event
from apps.audit.catalog import Result
payload=json.loads(sys.argv[4])
now=datetime.fromisoformat(payload['moment'])
timezone.now=lambda:now
if payload['user_id'] is None:
    context=AuditContext(identity_key='a'*64)
else:
    from apps.accounts.models import User
    from django.test import RequestFactory
    user=User.objects.get(pk=payload['user_id'])
    context=request_context(RequestFactory().post('/password/change/'),actor=user,target=user,scope='full')
print('READY',flush=True)
deadline=time.monotonic()+15
while not Path(sys.argv[3]).exists():
    if time.monotonic()>deadline: raise RuntimeError('barrier timeout')
    time.sleep(0.01)
record_event(context,payload['action'],Result.FAILURE,payload['reason'])
"""
    barrier = tmp_path / "start-audit-writers"
    payload = json.dumps(
        {
            "moment": moment.isoformat(),
            "action": action,
            "reason": reason,
            "user_id": user_id,
        }
    )
    processes = [
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                script,
                str(database),
                str(directory),
                str(barrier),
                payload,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        for _ in range(2)
    ]
    try:
        assert all(
            process.stdout.readline().strip() == "READY" for process in processes
        )
        barrier.touch()
        for process in processes:
            _, error = process.communicate(timeout=30)
            assert process.returncode == 0, error
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.communicate()
