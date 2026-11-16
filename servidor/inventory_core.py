"""KiosTap commerce inventory: tenant-isolated recipes, stock ledger, historical COGS.

Canonical commerce DB only. No imports from the standalone v0.62 demo.
Amounts are integer milli-units of the displayed ingredient unit (0.001 precision).
Stock is consumed once, atomically on successful cash settlement, not on a pending QR order.
"""
from __future__ import annotations
import json
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


def create_schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS inventory_ingredients (
      business_id TEXT NOT NULL,
      id TEXT NOT NULL,
      name TEXT NOT NULL,
      unit TEXT NOT NULL,
      stock_milli INTEGER NOT NULL DEFAULT 0 CHECK(stock_milli>=0),
      alert_milli INTEGER NOT NULL DEFAULT 0 CHECK(alert_milli>=0),
      cost_per_unit_cents INTEGER CHECK(cost_per_unit_cents>=0),
      PRIMARY KEY(business_id,id),
      FOREIGN KEY(business_id) REFERENCES businesses(id)
    );
    CREATE TABLE IF NOT EXISTS inventory_recipes (
      business_id TEXT NOT NULL,
      product_id TEXT NOT NULL,
      ingredient_id TEXT NOT NULL,
      quantity_milli INTEGER NOT NULL CHECK(quantity_milli>0),
      PRIMARY KEY(business_id,product_id,ingredient_id),
      FOREIGN KEY(business_id,ingredient_id) REFERENCES inventory_ingredients(business_id,id)
    );
    CREATE TABLE IF NOT EXISTS inventory_extra_recipes (
      business_id TEXT NOT NULL,product_id TEXT NOT NULL,extra_id TEXT NOT NULL,
      ingredient_id TEXT NOT NULL,quantity_milli INTEGER NOT NULL CHECK(quantity_milli>0),
      PRIMARY KEY(business_id,product_id,extra_id,ingredient_id),
      FOREIGN KEY(business_id,ingredient_id) REFERENCES inventory_ingredients(business_id,id)
    );
    CREATE TABLE IF NOT EXISTS inventory_movements (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      business_id TEXT NOT NULL,
      ingredient_id TEXT NOT NULL,
      delta_milli INTEGER NOT NULL,
      reason TEXT NOT NULL,
      actor_id TEXT,
      order_id TEXT,
      recorded_at TEXT NOT NULL,
      FOREIGN KEY(business_id,ingredient_id) REFERENCES inventory_ingredients(business_id,id)
    );
    CREATE INDEX IF NOT EXISTS ix_inventory_movements_biz ON inventory_movements(business_id,recorded_at);
    CREATE TABLE IF NOT EXISTS inventory_order_costs (
      business_id TEXT NOT NULL,
      order_id TEXT NOT NULL,
      estimated_cost_cents INTEGER,
      complete INTEGER NOT NULL CHECK(complete IN (0,1)),
      details_json TEXT NOT NULL,
      captured_at TEXT NOT NULL,
      PRIMARY KEY(business_id,order_id),
      FOREIGN KEY(order_id) REFERENCES orders(id)
    );
    ''')


def require_stock(db,bid,order_id,items,actor_id,at):
    """Called inside the parent BEGIN IMMEDIATE transaction just before marking paid.

    If an item has no recipe/cost, snapshot remains incomplete; unconfigured items
    do not affect stock. Stock shortage aborts the ENTIRE parent cash transaction.
    """
    existing=db.execute('SELECT 1 FROM inventory_order_costs WHERE business_id=? AND order_id=?',(bid,order_id)).fetchone()
    if existing: raise ValueError('El costo del pedido ya fue asentado')
    qty_by_product=defaultdict(int)
    for item in items:
        qty_by_product[item['product_id']]+=item['quantity']
    required=defaultdict(int)
    # Extras/special modifications need their own recipes; don't claim complete margin.
    missing=[]
    detail=[]; known_cost=0
    for pid,qty in qty_by_product.items():
        recipe=db.execute('''SELECT r.ingredient_id,r.quantity_milli,i.name,i.stock_milli,i.cost_per_unit_cents
          FROM inventory_recipes r JOIN inventory_ingredients i
            ON i.business_id=r.business_id AND i.id=r.ingredient_id
          WHERE r.business_id=? AND r.product_id=?''',(bid,pid)).fetchall()
        if not recipe:
            missing.append(pid);continue
        for r in recipe:
            consumed=qty*r['quantity_milli']
            required[r['ingredient_id']]+=consumed
            cost=r['cost_per_unit_cents']
            if cost is None:
                missing.append(pid)
            else:
                known_cost+=Decimal(consumed)*Decimal(cost)/Decimal(1000)
            detail.append({'product_id':pid,'ingredient_id':r['ingredient_id'],
                           'quantity_milli':consumed,'cost_per_unit_cents':cost})
    for item in items:
        for extra in item.get('extras',[]):
            eid=extra.get('id');pid=item['product_id']
            recipe=db.execute("""SELECT r.ingredient_id,r.quantity_milli,i.cost_per_unit_cents
              FROM inventory_extra_recipes r JOIN inventory_ingredients i ON i.business_id=r.business_id AND i.id=r.ingredient_id
              WHERE r.business_id=? AND r.product_id=? AND r.extra_id=?""",(bid,pid,eid)).fetchall() if eid else []
            if not recipe:missing.append(pid);continue
            for r in recipe:
                consumed=item['quantity']*r['quantity_milli'];required[r['ingredient_id']]+=consumed
                cost=r['cost_per_unit_cents']
                if cost is None:missing.append(pid)
                else:known_cost+=Decimal(consumed)*Decimal(cost)/Decimal(1000)
                detail.append({'product_id':pid,'extra_id':eid,'ingredient_id':r['ingredient_id'],
                               'quantity_milli':consumed,'cost_per_unit_cents':cost})
    for iid,amount in required.items():
        updated=db.execute('''UPDATE inventory_ingredients SET stock_milli=stock_milli-?
          WHERE business_id=? AND id=? AND stock_milli>=?''',(amount,bid,iid,amount))
        if updated.rowcount!=1:
            raise ValueError('Inventario insuficiente para ingrediente '+iid)
        db.execute('''INSERT INTO inventory_movements
          (business_id,ingredient_id,delta_milli,reason,actor_id,order_id,recorded_at)
          VALUES (?,?,?,?,?,?,?)''',(bid,iid,-amount,'Preparación o cobro',actor_id,order_id,at))
    complete=not missing
    cogs=int(known_cost.quantize(Decimal('1'),rounding=ROUND_HALF_UP)) if complete else None
    db.execute('''INSERT INTO inventory_order_costs
      (business_id,order_id,estimated_cost_cents,complete,details_json,captured_at)
      VALUES (?,?,?,?,?,?)''',(bid,order_id,cogs,int(complete),
          json.dumps({'components':detail,'products_without_full_cost':sorted(set(missing))},ensure_ascii=False),at))
    return {'complete':complete,'estimated_cost_cents':cogs}


def profitability(db,bid):
    refund_column=any(r['name']=='refund_total_cents' for r in db.execute('PRAGMA table_info(orders)'))
    net='o.total_cents-o.refund_total_cents' if refund_column else 'o.total_cents'
    rows=db.execute(f'''SELECT o.id,({net}) AS total_cents,o.refunded_at,c.estimated_cost_cents,c.complete
       FROM orders o LEFT JOIN inventory_order_costs c ON c.order_id=o.id AND c.business_id=o.business_id
       WHERE o.business_id=? AND o.paid_at IS NOT NULL''',(bid,)).fetchall()
    active=[r for r in rows if not r['refunded_at']]
    known=[r for r in active if r['complete']==1 and r['estimated_cost_cents'] is not None]
    unknown=len(active)-len(known)
    return {'currency':'MXN','orders_paid':len(rows),'orders_not_refunded':len(active),
        'orders_with_complete_cost':len(known),'orders_without_complete_cost':unknown,
        'sales_not_refunded_cents':sum(r['total_cents'] for r in active),
        'sales_with_known_cost_cents':sum(r['total_cents'] for r in known),
        'known_ingredient_cost_cents':sum(r['estimated_cost_cents'] for r in known),
        'estimated_contribution_known_only_cents':sum(r['total_cents']-r['estimated_cost_cents'] for r in known),
        'warning':'No es utilidad neta: faltan impuestos, gastos operativos, costos desconocidos y posibles pérdidas por devoluciones.'}

