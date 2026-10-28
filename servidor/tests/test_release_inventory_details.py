from pathlib import Path
import sqlite3
from inventory_core import create_schema, require_stock, profitability

def test_cost_unknown_when_modifiers_have_no_recipe(tmp_path):
    c=sqlite3.connect(tmp_path/'db.sqlite3');c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('CREATE TABLE businesses(id TEXT PRIMARY KEY)')
    c.execute('CREATE TABLE orders(id TEXT PRIMARY KEY,business_id TEXT,paid_at TEXT,refunded_at TEXT,total_cents INTEGER)')
    c.execute("INSERT INTO businesses VALUES('b1')")
    c.execute("INSERT INTO orders VALUES('o1','b1','2026-10-27',NULL,20000)")
    create_schema(c)
    c.execute("INSERT INTO inventory_ingredients(business_id,id,name,unit,stock_milli,cost_per_unit_cents) VALUES('b1','i1','Ingrediente','pieza',10000,200)")
    c.execute("INSERT INTO inventory_recipes VALUES('b1','p1','i1',1000)")
    x=require_stock(c,'b1','o1',[{'product_id':'p1','quantity':1,'extras':[{'name':'extra','price_cents':1000}]}],'actor','2026-10-27')
    assert x['complete'] is False and x['estimated_cost_cents'] is None
    result=profitability(c,'b1')
    assert result['orders_without_complete_cost']==1
    assert result['estimated_contribution_known_only_cents']==0
    c.close()
