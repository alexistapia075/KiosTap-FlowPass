"""Create one source release; never copy runtime data or credentials into it."""
from pathlib import Path
import argparse,hashlib,json,zipfile
ROOT=Path(__file__).resolve().parents[2]
PRIVATE_DIRS={'data','backups','uploads','__pycache__','.pytest_cache','.git','node_modules','.venv','validation','build','dist','.gradle'}
def allowed(p):
 rel=p.relative_to(ROOT)
 if any(part in PRIVATE_DIRS for part in rel.parts):return False
 name=p.name.lower()
 if name.startswith('.env') and name!='.env.example':return False
 return not (name.endswith(('.sqlite','.sqlite3','.db','.sqlite3-wal','.sqlite3-shm','.pem','.key','.p12','.pyc','.zip','.jks','.keystore','.apk','.aab','.exe','.dmg')) or name in {'tracking_secret.bin','mfa_master_key.bin','manifiesto_archivos.json','local.properties'})
def build(output):
 files=sorted(p for p in ROOT.rglob('*') if p.is_file() and allowed(p))
 manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
 with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
  for p in files:z.write(p,'KiosTap-FlowPass/'+str(p.relative_to(ROOT)))
  z.writestr('KiosTap-FlowPass/MANIFIESTO_ARCHIVOS.json',json.dumps(manifest,indent=2,ensure_ascii=False))
 from verify_package_v045 import check
 check(output)
 return len(files)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args()
 print('Source files:',build(args.output.resolve()))
