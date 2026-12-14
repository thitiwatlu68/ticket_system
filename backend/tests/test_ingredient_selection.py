"""Ingredient selections, trusted pricing, and sold-out enforcement through the live API."""
import httpx
import pytest
from tests.test_flow import A, login


@pytest.fixture
def order_context():
    front = login('front1')
    sid = httpx.post(A + '/sessions/takeaway', headers=front).json()['id']
    menu = httpx.get(A + '/menu').json()
    item = next(i for c in menu['categories'] for i in c['items'] if i['name'] == 'กะเพรา')
    try:
        yield front, sid, item
    finally:
        items = httpx.get(A + f'/sessions/{sid}', headers=front).json()['items']
        for line in items:
            if line['status'] == 'pending':
                httpx.post(A + f"/order-items/{line['id']}/cancel", headers=front, json={'reason': 'ทดสอบตัวเลือกวัตถุดิบ'})
        httpx.post(A + f'/sessions/{sid}/close-empty', headers=front)


def selected(item, *labels):
    return [o['id'] for g in item['option_groups'] for o in g['options'] if o['name'] in labels]


def place(ctx, ids, **extra):
    front, sid, item = ctx
    return httpx.post(A + '/orders', headers=front, json={'session_id': sid, 'items': [
        {'menu_item_id': item['id'], 'quantity': 1, 'option_ids': ids, **extra}]})


def test_mix_proteins_and_price_snapshot(order_context):
    front, sid, item = order_context
    r = place(order_context, selected(item, 'หมูกรอบ', 'หมูสับ', 'เผ็ดกลาง'), unit_price=1)
    assert r.status_code == 201, r.text
    bill = httpx.get(A + f'/sessions/{sid}', headers=front).json()
    assert bill['total_amount'] == 90  # 45 + 30 + 15, supplied client price is ignored
    assert {o['name'] for o in bill['items'][0]['options']} >= {'หมูกรอบ', 'หมูสับ'}
    kitchen = httpx.get(A + '/kitchen/queue', headers=login('kitchen1')).json()
    assert 'หมูกรอบ' in str(kitchen) and 'หมูสับ' in str(kitchen)


def test_protein_required_and_duplicate_rejected(order_context):
    _, _, item = order_context
    assert place(order_context, selected(item, 'เผ็ดกลาง')).json()['code'] == 'OPTION_REQUIRED'
    ids = selected(item, 'หมูกรอบ', 'เผ็ดกลาง')
    assert place(order_context, ids + ids).json()['code'] == 'BAD_OPTION'


def test_sold_out_blocks_stale_selection_and_reopens(order_context):
    _, _, item = order_context
    kitchen = login('kitchen1')
    ing = next(i for i in httpx.get(A + '/ingredients', headers=kitchen).json() if i['name'] == 'หมูกรอบ')
    url = A + f"/ingredients/{ing['id']}/status"
    try:
        assert httpx.patch(url, headers=kitchen, json={'status': 'out'}).status_code == 200
        menu = httpx.get(A + '/menu').json()
        fresh = next(i for c in menu['categories'] for i in c['items'] if i['id'] == item['id'])
        option = next(o for g in fresh['option_groups'] for o in g['options'] if o['name'] == 'หมูกรอบ')
        assert option['available'] is False
        assert place(order_context, selected(item, 'หมูกรอบ', 'เผ็ดกลาง')).json()['code'] == 'SOLD_OUT'
        assert httpx.patch(url, headers=kitchen, json={'status': 'available'}).status_code == 200
        assert place(order_context, selected(item, 'หมูกรอบ', 'เผ็ดกลาง')).status_code == 201
    finally:
        httpx.patch(url, headers=kitchen, json={'status': ing['status']})
