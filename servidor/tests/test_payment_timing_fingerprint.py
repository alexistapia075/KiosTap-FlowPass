"""Payment timing changes the idempotency fingerprint without breaking historical requests."""
from types import SimpleNamespace
from reliability_core import order_request_fingerprint

def test_payment_choice_is_part_of_fingerprint():
 line=SimpleNamespace(product_id='p1',quantity=1,extra_ids=[],note='')
 common=dict(mode='here',customer='',lines=[line],table_id='t1',expected_total_cents=5000)
 before=SimpleNamespace(**common,payment_timing='before')
 after=SimpleNamespace(**common,payment_timing='after')
 old=SimpleNamespace(**common)
 assert order_request_fingerprint(before,b'secret')!=order_request_fingerprint(after,b'secret')
 assert order_request_fingerprint(before,b'secret')!=order_request_fingerprint(old,b'secret')

def test_missing_payment_choice_keeps_old_fingerprint():
 line=SimpleNamespace(product_id='p1',quantity=1,extra_ids=[],note='')
 common=dict(mode='here',customer='',lines=[line],table_id=None,expected_total_cents=None)
 original=SimpleNamespace(**common)
 upgraded=SimpleNamespace(**common,payment_timing=None)
 assert order_request_fingerprint(original,b'secret')==order_request_fingerprint(upgraded,b'secret')
