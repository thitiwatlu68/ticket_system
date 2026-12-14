"""Actionable notifications survive reloads and disappear when the underlying work is resolved."""
import httpx
import psycopg
from tests.test_flow import A, DSN, login


def test_front_alerts_follow_bill_ready_and_overdue_lifecycle():
    front, kitchen, owner = login('front1'), login('kitchen1'), login('owner')
    created = httpx.post(A + '/sessions/takeaway', headers=front)
    assert created.status_code == 201
    sid = created.json()['id']
    try:
        url = httpx.get(A + f'/sessions/{sid}/link', headers=front).json()['url']
        customer = {'X-Session-Token': url.split('t=')[1]}
        menu = httpx.get(A + '/menu').json()
        water = next(item for category in menu['categories'] for item in category['items'] if item['name'] == 'น้ำเปล่า')
        result = httpx.post(A + '/orders', headers=customer, json={'items':[
            {'menu_item_id':water['id'],'quantity':2,'option_ids':[]},
            {'menu_item_id':water['id'],'quantity':1,'option_ids':[]},
        ]})
        assert result.status_code == 201
        ready_id, late_id = [item['order_item_id'] for item in result.json()['items']]
        assert httpx.post(A + f'/order-items/{ready_id}/claim', headers=kitchen).status_code == 200
        assert httpx.patch(A + f'/order-items/{ready_id}/status', headers=kitchen, json={'status':'ready'}).status_code == 200
        minutes = int(httpx.get(A + '/settings', headers=front).json()['kitchen_alert_minutes'])
        with psycopg.connect(DSN) as conn:
            conn.execute('UPDATE order_items SET created_at=now()-make_interval(mins => %s) WHERE id=%s', (minutes+1,late_id))
        assert httpx.post(A + '/sessions/current/request-bill', headers=customer).status_code == 200

        def alerts_for_test_round():
            response = httpx.get(A + '/front/board', headers=front)
            assert response.status_code == 200
            board = response.json()
            values = {f"bill-{row['session_id']}" for row in board['tables']+board['takeaways']
                      if row['session_id']==sid and row['session_status']=='bill_requested'}
            values |= {f"ready-{row['id']}" for row in board['ready_items'] if row['session_id']==sid}
            values |= {f"overdue-{row['id']}" for row in board['overdue_items'] if row['session_id']==sid}
            return values

        expected = {f'bill-{sid}',f'ready-{ready_id}',f'overdue-{late_id}'}
        assert alerts_for_test_round() == expected
        assert alerts_for_test_round() == expected  # reloading doesn't append duplicate events
        assert httpx.patch(A + f'/order-items/{ready_id}/status', headers=front, json={'status':'served'}).status_code == 200
        assert alerts_for_test_round() == {f'bill-{sid}',f'overdue-{late_id}'}
        assert httpx.post(A + f'/order-items/{late_id}/cancel', headers=front, json={'reason':'จบการทดสอบแจ้งเตือน'}).status_code == 200
        assert alerts_for_test_round() == {f'bill-{sid}'}
        assert httpx.post(A + f'/admin/order-items/{ready_id}/override', headers=owner, json={'status':'cancelled','reason':'จบชุดทดสอบแจ้งเตือน แยกจากข้อมูลผู้ใช้'}).status_code == 200
        assert httpx.post(A + f'/sessions/{sid}/close-empty', headers=front).status_code == 200
        assert alerts_for_test_round() == set()
    finally:
        bill = httpx.get(A + f'/sessions/{sid}', headers=front).json()
        if bill.get('status') != 'closed':
            for item in bill.get('items',[]):
                if item['status'] != 'cancelled':
                    httpx.post(A + f"/admin/order-items/{item['id']}/override", headers=owner,
                               json={'status':'cancelled','reason':'เก็บกวาดเฉพาะชุดทดสอบแจ้งเตือน'})
            httpx.post(A + f'/sessions/{sid}/close-empty', headers=front)
