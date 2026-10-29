from pathlib import Path
import sys,zipfile,pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verify_package_v045 import check
@pytest.mark.parametrize('private',['servidor/data/mesa_lista.sqlite3','tracking_secret.bin','.env','.env.production','secret.pem'])
def test_reject_runtime_and_credentials(tmp_path,private):
 p=tmp_path/'bad.zip'
 with zipfile.ZipFile(p,'w') as z:z.writestr(private,'test-only')
 with pytest.raises(RuntimeError):check(p)
def test_accept_environment_template(tmp_path):
 p=tmp_path/'source.zip'
 with zipfile.ZipFile(p,'w') as z:z.writestr('.env.example','MESA_PRODUCTION=1')
 check(p)

@pytest.mark.parametrize('private',['instalables/android/release.jks','instalables/android/local.properties','instalables/android/app/build/app.apk','instalables/desktop/dist/app.exe'])
def test_builder_excludes_native_credentials_and_outputs(private):
 from build_release import ROOT,allowed
 assert not allowed(ROOT/private)
