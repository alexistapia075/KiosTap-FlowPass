"""V58 owner analytics: ledger-accurate period comparisons and operating trends.

Read-only, tenant-scoped queries. All amounts are integer cents; no new money
movements, bank payment claims, or unsupported net-profit calculations.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone as utc_timezone
from fastapi import HTTPException, Request

PERIODS=(7,30,90)
ACTIVITY_ACTIONS=('order_created','restaurant_payment','manual_sale',
                  'restaurant_refund','cash_refund','kitchen_stage','status_changed')


def attach(app, connection, require_business, business_tz):
    @app.get('/api/businesses/{bid}/finance/insights')
    def insights(bid:str, request:Request, days:int=30, until:str|None=None):
        require_business(request,bid,('owner',))
        if days not in PERIODS:
            raise HTTPException(422,'Selecciona un periodo de 7, 30 o 90 días')
        if until is None:
            end_day=datetime.now(business_tz).date()
        else:
            try:
                end_day=datetime.strptime(until,'%Y-%m-%d').date()
                if end_day.isoformat()!=until:raise ValueError()
            except ValueError:
                raise HTTPException(422,'Fecha inválida')
        start_day=end_day-timedelta(days=days-1)
        prior_end=start_day-timedelta(days=1)
        prior_start=prior_end-timedelta(days=days-1)
        start_local=datetime.combine(prior_start,datetime.min.time(),tzinfo=business_tz)
        end_local=datetime.combine(end_day+timedelta(days=1),datetime.min.time(),tzinfo=business_tz)
        lower=start_local.astimezone(utc_timezone.utc).isoformat()
        current_lower=datetime.combine(start_day,datetime.min.time(),tzinfo=business_tz).astimezone(utc_timezone.utc).isoformat()
        upper=end_local.astimezone(utc_timezone.utc).isoformat()

        def zero():
            return {'gross_cents':0,'refunded_cents':0,'expenses_cents':0,
                    'tips_cents':0,'refunded_tips_cents':0,'collection_count':0,
                    'quick_sale_count':0,'paid_order_count':0,'order_value_cents':0,
                    'average_order_ticket_cents':0,'net_sales_cents':0,
                    'cashflow_after_expenses_cents':0}
        cur=zero();prior=zero()
        hourly=[{'hour':hour,'gross_cents':0,'collection_count':0,
                 'paid_order_count':0,'order_value_cents':0} for hour in range(24)]
        weekday=[{'weekday':index,'gross_cents':0,'days':0} for index in range(7)]
        for n in range(days):
            weekday[(start_day+timedelta(days=n)).weekday()]['days']+=1
        staff=defaultdict(lambda:{
            'order_created':0,'restaurant_payment':0,'manual_sale':0,
            'restaurant_refund':0,'cash_refund':0,
            'kitchen_stage':0,'status_changed':0})
        names={}

        def at_local(stamp):
            return datetime.fromisoformat(stamp).astimezone(business_tz)
        def bucket(ts):
            if not ts:return None,None
            loc=at_local(ts)
            d=loc.date()
            if start_day<=d<=end_day:return cur,loc
            if prior_start<=d<=prior_end:return prior,loc
            return None,None
        def amount(ts,field,cents,collection=False,quick=False):
            target,local=bucket(ts)
            if target is None:return
            target[field]+=int(cents or 0)
            if collection:target['collection_count']+=1
            if quick:target['quick_sale_count']+=1
            if target is cur and field=='gross_cents':
                hourly[local.hour]['gross_cents']+=int(cents or 0)
                weekday[local.weekday()]['gross_cents']+=int(cents or 0)
                if collection:hourly[local.hour]['collection_count']+=1

        with connection() as con:
            # A single cash/payment record is counted once, in the LOCAL day
            # when it was recorded. Partial tenders are collection events.
            for row in con.execute("""SELECT kind,amount_cents,created_at FROM kt_manual_entries
                  WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                if row['kind']=='sale':
                    amount(row['created_at'],'gross_cents',row['amount_cents'],collection=True,quick=True)
                else:
                    amount(row['created_at'],'expenses_cents',row['amount_cents'])
            for row in con.execute("""SELECT amount_cents,tip_cents,created_at FROM restaurant_payments
                  WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                amount(row['created_at'],'gross_cents',row['amount_cents'],collection=True)
                amount(row['created_at'],'tips_cents',row['tip_cents'])
            for row in con.execute("""SELECT amount_cents,tip_cents,created_at FROM restaurant_refunds
                  WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                amount(row['created_at'],'refunded_cents',row['amount_cents'])
                amount(row['created_at'],'refunded_tips_cents',row['tip_cents'])
            # Legacy orders have no tender rows. These remain cash sales.
            # Payment-backed orders must not be counted again via their total.
            for row in con.execute("""SELECT o.total_cents,o.paid_at,o.refunded_at,
                  EXISTS(SELECT 1 FROM restaurant_payments p
                    WHERE p.business_id=o.business_id AND p.order_id=o.id) AS has_tender
                  FROM orders o
                  WHERE o.business_id=? AND o.paid_at IS NOT NULL
                    AND o.status IN ('paid','ready','delivered')
                    AND ((o.paid_at>=? AND o.paid_at<?)
                     OR (o.refunded_at>=? AND o.refunded_at<?))""",
                    (bid,lower,upper,lower,upper)):
                if not row['has_tender']:
                    amount(row['paid_at'],'gross_cents',row['total_cents'],collection=True)
                    amount(row['refunded_at'],'refunded_cents',row['total_cents'])

            # Ticket metrics use distinct completed orders, not payment rows:
            # one order may have several partial collections.
            for row in con.execute("""SELECT id,total_cents,paid_at
                  FROM orders WHERE business_id=? AND paid_at>=? AND paid_at<?
                    AND status IN ('paid','ready','delivered')
                    AND refunded_at IS NULL""",(bid,lower,upper)):
                target,local=bucket(row['paid_at'])
                if target is None:continue
                target['paid_order_count']+=1
                target['order_value_cents']+=int(row['total_cents'] or 0)
                if target is cur:
                    hourly[local.hour]['paid_order_count']+=1
                    hourly[local.hour]['order_value_cents']+=int(row['total_cents'] or 0)

            # Activity means LOGGED ACTIONS, never attributed sales or
            # commissions. Public QR orders have no staff actor.
            marks=','.join('?' for _ in ACTIVITY_ACTIONS)
            for row in con.execute("""SELECT a.actor_id,a.action,a.created_at,u.display_name FROM audit a
                  LEFT JOIN users u ON u.id=a.actor_id
                  WHERE a.business_id=? AND a.actor_id IS NOT NULL
                    AND a.created_at>=? AND a.created_at<?
                    AND a.action IN ("""+marks+""")""",
                    (bid,lower,upper,*ACTIVITY_ACTIONS)):
                target,_=bucket(row['created_at'])
                # Only current-period actions are shown for staff.
                if target is not cur:continue
                actor=row['actor_id']
                staff[actor][row['action']]+=1
                names[actor]=row['display_name'] or 'Usuario sin nombre'

            # A snapshot is a known historical ingredient cost, not profit.
            # Fully refunded or partially refunded orders do not contribute
            # to the illustrative contribution figure.
            cost={'orders_with_snapshot':0,'orders_with_complete_cost':0,
                  'orders_without_complete_cost':0,'eligible_orders':0,
                  'known_ingredient_cost_cents':0,'estimated_contribution_cents':0}
            for row in con.execute("""SELECT c.estimated_cost_cents,c.complete,
                       o.total_cents,o.refunded_at,o.refund_total_cents,
                       o.paid_at,o.service_managed,o.settled_cents
                  FROM inventory_order_costs c JOIN orders o
                    ON o.business_id=c.business_id AND o.id=c.order_id
                  WHERE c.business_id=? AND c.captured_at>=? AND c.captured_at<?""",
                    (bid,current_lower,upper)):
                # Snapshot captures are historical, so current ingredient prices
                # are not substituted and no inventory quantities are modified.
                cost['orders_with_snapshot']+=1
                if row['complete'] and row['estimated_cost_cents'] is not None:
                    cost['orders_with_complete_cost']+=1
                    fully_settled=bool(row['paid_at']) and (
                        not row['service_managed'] or row['settled_cents']>=row['total_cents'])
                    if fully_settled and not row['refunded_at'] and not row['refund_total_cents']:
                        cost['eligible_orders']+=1
                        cost['known_ingredient_cost_cents']+=int(row['estimated_cost_cents'])
                        cost['estimated_contribution_cents']+=int(row['total_cents'])-int(row['estimated_cost_cents'])
                else:
                    cost['orders_without_complete_cost']+=1

        for item in (cur,prior):
            item['net_sales_cents']=item['gross_cents']-item['refunded_cents']
            item['average_order_ticket_cents']=(
                round(item['order_value_cents']/item['paid_order_count'])
                if item['paid_order_count'] else 0)
            item['cashflow_after_expenses_cents']=item['net_sales_cents']-item['expenses_cents']
        for row in weekday:
            row['average_per_day_cents']=round(row['gross_cents']/row['days']) if row['days'] else 0
        def change(field):
            before=prior[field];after=cur[field]
            return round((after-before)/abs(before)*100,1) if before else None
        comparisons={k:change(k) for k in
                     ('gross_cents','refunded_cents','expenses_cents','net_sales_cents',
                      'cashflow_after_expenses_cents','collection_count','paid_order_count',
                      'order_value_cents','average_order_ticket_cents')}
        people=[{'actor_id':uid,'display_name':names.get(uid,'Usuario sin nombre'),
                 **actions,'total_actions':sum(actions.values())}
                for uid,actions in staff.items()]
        people.sort(key=lambda row:(-row['total_actions'],row['display_name']))
        return {
            'days':days,'from':start_day.isoformat(),'until':end_day.isoformat(),
            'previous_from':prior_start.isoformat(),'previous_until':prior_end.isoformat(),
            'current':cur,'previous':prior,'changes_pct':comparisons,
            'hourly':hourly,'weekdays':weekday,'staff_activity':people[:12],
            'cost_coverage':cost,
            'notes':{
                'collection':'Un cobro es una operación registrada; un pedido puede tener varios abonos.',
                'hours':'Los horarios reflejan cobros brutos, no pedidos creados ni devoluciones.',
                'staff':'Actividad registrada por usuario; no atribuye ventas, comisiones ni productividad individual.',
                'cost':'Contribución estimada solo de pedidos completamente pagados, con costo histórico completo y sin devoluciones. No es utilidad neta: faltan gastos, impuestos y otros costos.',
                'previous':'La comparación utiliza un periodo inmediatamente anterior de la misma duración.'
            }}
