"""Large-history finance regression: never truncate old orders after 30,000 sales.

Runs only against a freshly created temporary KiosTap database.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server

N=30025
bid='history-biz'
at='2026-11-17T12:00:00+00:00'
with server.connection() as con:
 con.execute("""INSERT INTO businesses(id,slug,name,created_at)
  VALUES(?,?,?,?)""",(bid,'history-business','History',at))
 lines='[{"name":"Café","quantity":1,"subtotal_cents":100}]'
 rows=((f'history-{i:05d}',bid,i+1,'2026-11-17','paid',lines,
        100,at,at,at) for i in range(N))
 con.executemany("""INSERT INTO orders
  (id,business_id,folio,business_day,status,items,total_cents,
   created_at,updated_at,paid_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",rows)
 # One service-managed payment MUST supersede the legacy order total.
 con.execute("""INSERT INTO restaurant_payments
  (id,business_id,order_id,shift_id,method,amount_cents,tip_cents,
   received_cents,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
  ('historic-tender',bid,'history-30024','old-shift','card',100,0,100,at))
 with_items=con.execute('SELECT count(*) FROM orders WHERE business_id=?',(bid,)).fetchone()[0]
 assert with_items==N
 result=server.report_data(con,bid)
 assert result['gross_count']==N,result
 assert result['gross_cents']==N*100,result
 assert result['net_cents']==N*100,result
 assert result['by_product'][0]['quantity']==N,result
print('LARGE_HISTORY_REPORT_NO_TRUNCATION_OK')
'''

def test_reports_are_not_capped_at_30000_paid_orders():
    with tempfile.TemporaryDirectory(prefix='kt-history-report-') as directory:
        env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=120)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
