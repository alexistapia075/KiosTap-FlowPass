"""v0.23 protected, staged, opt-in manual reminder planning; never sends messages."""
import os,subprocess,sys,tempfile
from pathlib import Path
from test_flowpass_confirm_reminders_v022 import SCENARIO as ORIGINAL
ROOT=Path(__file__).resolve().parents[1]
extra='''
 pref=ok(req('GET',base+'/appointments/reminders/preferences',tok))
 assert pref['automatic_delivery_enabled'] is False and pref['first_hours']==24 and pref['second_hours']==2
 assert req('GET',base+'/appointments/reminders/preferences',b['token']).status_code==403
 assert req('PUT',base+'/appointments/reminders/preferences',b['token'],{'enabled':True,'first_hours':48,'second_hours':2}).status_code==403
 pref=ok(req('PUT',base+'/appointments/reminders/preferences',tok,{'enabled':True,'first_hours':48,'second_hours':2}))
 assert pref['first_hours']==48 and not pref['automatic_delivery_enabled']
 q=ok(req('GET',base+'/appointments/reminders/queue?horizon_hours=144',tok))
 assert q['channel']=='manual_whatsapp' and len([i for i in q['items'] if i['appointment_id']==aid])==2
 assert 'token' not in str(q)
 assert req('GET',base+'/appointments/reminders/queue',b['token']).status_code==403
 assert req('POST',base+'/appointments/reminders/queue/'+aid+'/48/mark',b['token'],{'action':'marked_sent'}).status_code==403
 res=ok(req('POST',base+'/appointments/reminders/queue/'+aid+'/48/mark',tok,{'action':'marked_sent'}))
 assert res['delivery_verified'] is False
 assert next(i for i in ok(req('GET',base+'/appointments/reminders/queue?horizon_hours=144',tok))['items'] if i['appointment_id']==aid and i['stage_hours']==48)['status']=='marked_manually'
'''
scenario=ORIGINAL.replace(" moved=ok(req('POST'",extra+" moved=ok(req('POST'",1)
scenario=scenario.replace(" newsummary=ok(req('GET'",''' assert next(i for i in ok(req('GET',base+'/appointments/reminders/queue?horizon_hours=144',tok))['items'] if i['appointment_id']==aid and i['stage_hours']==48)['status']!='marked_manually'
 newsummary=ok(req('GET' ''',1)
def test_queue_and_prefs_v023():
 with tempfile.TemporaryDirectory(prefix='fp-v023-') as tmp:
  env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  p=subprocess.run([sys.executable,'-c',scenario],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=120)
  assert p.returncode==0,p.stdout+'\n'+p.stderr
