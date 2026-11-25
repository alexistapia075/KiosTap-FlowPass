"""Read-only commercial dashboard for platform administrators.

This API never exposes activation codes, token hashes or account passwords.
Mutations are still routed to existing authenticated commercial-plans endpoints.
"""
from __future__ import annotations
from datetime import timedelta
from fastapi import Request, HTTPException
from commercial_plans import PLANS
from feature_access import paid_until_utc, utc_now


def attach_commercial_console(app, connection, platform_auth):
    def status(business, license_row):
        if not business['active']:
            return 'suspended'
        if not license_row:
            return 'unlicensed'
        if license_row['status'] == 'revoked':
            return 'revoked'
        expiry = paid_until_utc(license_row['paid_until'])
        if not expiry or expiry <= utc_now():
            return 'expired'
        if expiry <= utc_now() + timedelta(days=14):
            return 'expiring'
        return 'active'

    def team(c, bid, include_people=False):
        """Platform-admin-only business roster. No passwords, tokens, or hashes.

        Count active staff memberships separately from actual product seats:
        one person can consume a seat in both products but counts once as a person.
        """
        rows=c.execute("""SELECT u.id,u.display_name,u.email,u.active user_active,
                    m.role,m.active member_active,
                    CASE WHEN a.user_id IS NULL THEN 0 ELSE 1 END archived,
                    COALESCE(k.enabled,0) kiosk_enabled,
                    COALESCE(k.suspended_plan,0) kiosk_suspended,
                    COALESCE(f.enabled,0) flowpass_enabled,
                    COALESCE(f.suspended_plan,0) flowpass_suspended
            FROM memberships m JOIN users u ON u.id=m.user_id
            LEFT JOIN archived_staff a ON a.business_id=m.business_id AND a.user_id=m.user_id
            LEFT JOIN kiosk_staff_seats k ON k.business_id=m.business_id AND k.user_id=m.user_id
            LEFT JOIN flowpass_staff_seats f ON f.business_id=m.business_id AND f.user_id=m.user_id
            WHERE m.business_id=? ORDER BY CASE WHEN m.role='owner' THEN 0 ELSE 1 END,
                                    m.active DESC,u.display_name COLLATE NOCASE""",(bid,)).fetchall()
        res={'total_accounts':len(rows),'active_accounts':0,'inactive_accounts':0,
             'retired_accounts':0,'owners':0,'cashiers':0,'kitchen':0,
             'kiosk_used':0,'flowpass_used':0,'kiosk_suspended':0,'flowpass_suspended':0}
        people=[]
        for row in rows:
            active=bool(row['user_active'] and row['member_active'] and not row['archived'])
            if row['archived']:res['retired_accounts']+=1
            if active:
                res['active_accounts']+=1
                if row['role']=='owner':res['owners']+=1
                elif row['role']=='cashier':res['cashiers']+=1
                elif row['role']=='kitchen':res['kitchen']+=1
            else:res['inactive_accounts']+=1
            if row['role']!='owner':
                # Matches the membership-based seat enforcement in commercial_plans.
                if row['member_active'] and row['kiosk_enabled']:res['kiosk_used']+=1
                if row['member_active'] and row['flowpass_enabled']:res['flowpass_used']+=1
                if row['kiosk_suspended'] and row['member_active']:res['kiosk_suspended']+=1
                if row['flowpass_suspended'] and row['member_active']:res['flowpass_suspended']+=1
            if include_people:
                people.append({'name':row['display_name'],'email':row['email'],'role':row['role'],
                    'active':active,'retired':bool(row['archived']),
                    'kiosk_seat':bool(row['kiosk_enabled'] and row['member_active'] and not row['archived']),
                    'flowpass_seat':bool(row['flowpass_enabled'] and row['member_active'] and not row['archived']),
                    'kiosk_suspended':bool(row['kiosk_suspended']),
                    'flowpass_suspended':bool(row['flowpass_suspended'])})
        if include_people:res['people']=people
        return res

    def details(c, b):
        r=c.execute('SELECT plan,status,extra_employees,paid_until,base_price_snapshot,included_snapshot,extra_price_snapshot,kiosk_staff_snapshot,policy_version,is_trial FROM commercial_licenses WHERE business_id=?',(b['id'],)).fetchone()
        p=PLANS.get(r['plan']) if r else None
        seats=c.execute('''SELECT COUNT(*) FROM flowpass_staff_seats s JOIN memberships m
                  ON m.business_id=s.business_id AND m.user_id=s.user_id
                  WHERE s.business_id=? AND s.enabled=1 AND m.active=1''',(b['id'],)).fetchone()[0]
        staff=team(c,b['id'])
        pending=c.execute('''SELECT COUNT(*) FROM commercial_codes WHERE business_id=?
                         AND redeemed_at IS NULL AND revoked_at IS NULL''',(b['id'],)).fetchone()[0]
        extra=r['extra_employees'] if r else 0
        price=(r['base_price_snapshot'] if r['base_price_snapshot'] is not None else p['price_mxn'])+(r['extra_price_snapshot'] if r['extra_price_snapshot'] is not None else (p['extra_price_mxn'] or 0))*extra if p else None
        limit=(r['included_snapshot'] if r['included_snapshot'] is not None else p['included_employees'])+extra if p and p['flowpass'] else None
        return {'id':b['id'],'name':b['name'],'slug':b['slug'],'created_at':b['created_at'],
                'business_active':bool(b['active']),'status':status(b,r),'is_trial':bool(r and r['is_trial']),
                'plan_id':r['plan'] if r else None,'plan_name':p['name'] if p else None,
                'paid_until':r['paid_until'] if r else None,'price_mxn':0 if r and r['is_trial'] else price,
                'flowpass_tier':p['flowpass'] if p else None,'employee_limit':limit,
                'flowpass_seats_used':seats,'membership_count':staff['active_accounts'],
                'team':staff,
                'kiosk_employee_limit':(r['kiosk_staff_snapshot']+extra if r['policy_version']>=1 and r['kiosk_staff_snapshot'] is not None else r['kiosk_staff_snapshot']) if r and p and p['orders'] else None,
                'kiosk_seats_used':staff['kiosk_used'],
                'pending_codes':pending,'extra_employees':extra}

    @app.get('/api/platform/console/overview')
    def console_overview(req: Request):
        platform_auth(req)
        with connection() as c:
            rows=c.execute('SELECT id,name,slug,active,created_at FROM businesses ORDER BY created_at DESC LIMIT 2000').fetchall()
            businesses=[details(c,b) for b in rows]
            activity=c.execute('''SELECT a.business_id,b.name AS business_name,a.action,a.created_at
                   FROM audit a JOIN businesses b ON b.id=a.business_id
                   WHERE a.action IN ('plan_code_issued','plan_code_revoked','commercial_plan_activated','commercial_plan_revoked','platform_business_created')
                   ORDER BY a.id DESC LIMIT 20''').fetchall()
        counts={s:sum(b['status']==s for b in businesses) for s in ('active','expiring','expired','revoked','unlicensed','suspended')}
        return {'team_totals':{k:sum(b['team'][k] for b in businesses) for k in ('total_accounts','active_accounts','retired_accounts','kiosk_used','flowpass_used')},
                'generated_at':utc_now().isoformat(),'total_businesses':len(businesses),'counts':counts,
                'pending_codes':sum(b['pending_codes'] for b in businesses),
                'active_monthly_reference_mxn':sum(b['price_mxn'] or 0 for b in businesses if b['status'] in ('active','expiring') and not b['is_trial']),
                'businesses':businesses,'activity':[dict(a) for a in activity]}

    @app.get('/api/platform/console/businesses/{bid}')
    def console_business_detail(bid: str, req: Request):
        platform_auth(req)
        with connection() as c:
            b=c.execute('SELECT id,name,slug,active,created_at FROM businesses WHERE id=?',(bid,)).fetchone()
            if not b:raise HTTPException(404,'Empresa no encontrada')
            owner=c.execute('''SELECT u.display_name,u.email FROM memberships m JOIN users u ON u.id=m.user_id
                       WHERE m.business_id=? AND m.role='owner' LIMIT 1''',(bid,)).fetchone()
            codes=c.execute('''SELECT id,plan,days,period_total_mxn,extra_employees,reference,is_trial,issued_at,redeemed_at,revoked_at
                   FROM commercial_codes WHERE business_id=? ORDER BY issued_at DESC LIMIT 80''',(bid,)).fetchall()
            audit=c.execute('''SELECT action,created_at,details FROM audit WHERE business_id=?
                   AND action IN ('plan_code_issued','plan_code_revoked','commercial_plan_activated','commercial_plan_revoked','platform_business_created')
                   ORDER BY id DESC LIMIT 40''',(bid,)).fetchall()
            item=details(c,b)
            roster=team(c,bid,include_people=True)
        return {'business':item,'team':roster,'owner':dict(owner) if owner else None,
                'codes':[dict(c)|{'status':'used' if c['redeemed_at'] else 'revoked' if c['revoked_at'] else 'pending'} for c in codes],
                'audit':[dict(a) for a in audit]}

    @app.get('/api/platform/console/activity')
    def console_activity(req: Request):
        """Global platform/staff audit, excluding order and customer details."""
        platform_auth(req)
        with connection() as c:
            rows=c.execute("""SELECT a.action,a.created_at,b.name AS business_name,b.id AS business_id
                FROM audit a JOIN businesses b ON b.id=a.business_id
                WHERE a.action LIKE 'plan_%' OR a.action LIKE 'commercial_%'
                   OR a.action LIKE 'platform_%' OR a.action LIKE 'staff_%'
                   OR a.action LIKE 'kiosk_%'
                ORDER BY a.id DESC LIMIT 250""").fetchall()
        return {'events':[dict(row) for row in rows],
                'note':'Acciones administrativas. No incluye pedidos ni datos privados de clientes.'}
