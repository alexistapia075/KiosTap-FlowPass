"""Run all KiosTap/FlowPass test modules independently, avoiding legacy shared state.
Usage (within servidor): python scripts/run_release_checks.py
"""
from pathlib import Path
import os, subprocess, sys, time

BASE=Path(__file__).resolve().parents[1]
tests=sorted((BASE/'tests').glob('test_*.py'))
failures=[]
counts=0
for case in tests:
    start=time.monotonic()
    cmd=([sys.executable,str(case)] if case.name in {
        'test_v093_security.py','test_v094_resilience.py','test_v095_live.py'}
        else [sys.executable,'-m','pytest','-q',str(case)])
    env={**os.environ,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
    try:
        result=subprocess.run(cmd,cwd=BASE,env=env,timeout=180,capture_output=True,text=True)
        out=result.stdout+'\n'+result.stderr
        okay=result.returncode==0
    except subprocess.TimeoutExpired:
        okay=False
        out='Timeout: more than 180 seconds'
    print(('OK  ' if okay else 'FAIL'),case.name,round(time.monotonic()-start,1),'s',flush=True)
    if not okay:
        failures.append(case.name)
        print(out[-3000:],flush=True)
print(f'{len(tests)-len(failures)}/{len(tests)} test modules completed successfully.')
if failures:
    sys.exit(1)
