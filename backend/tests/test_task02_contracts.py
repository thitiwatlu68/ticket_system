"""TASK-02: executable current contract, response conformance and WS revocation at handshake."""
import uuid
import httpx
import pytest
from jsonschema import validate
from openapi_spec_validator import validate as validate_openapi
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect
from tests.test_flow import A, BASE, WS, login, opts


def test_openapi_is_valid_and_every_operation_has_role_and_security():
    schema = httpx.get(BASE + '/openapi.json').json()
    validate_openapi(schema)
    for path, operations in schema['paths'].items():
        for method, operation in operations.items():
            assert 'x-roles' in operation, (method, path)
            assert 'security' in operation
            assert '400' in operation['responses']
            assert '422' not in operation['responses']
    for path in ('/api/v1/tables/{table_id}/sessions', '/api/v1/orders',
                 '/api/v1/order-items/{item_id}/claim', '/api/v1/order-items/{item_id}/cancel',
                 '/api/v1/sessions/{session_id}/pay'):
        assert any('$ref' in response.get('content', {}).get('application/json', {}).get('schema', {})
                   for code, response in schema['paths'][path]['post']['responses'].items() if code.startswith('2'))


def test_actual_validation_error_matches_contract():
    schema = httpx.get(BASE + '/openapi.json').json()
    result = httpx.post(A + '/auth/login', json={})
    assert result.status_code == 400
    assert result.json()['code'] == 'VALIDATION_ERROR'
    validate(result.json(), {'$ref': '#/components/schemas/ApiErrorResponse', 'components': schema['components']})


def test_core_response_schemas_and_closed_qr_ws_rejected():
    schema = httpx.get(BASE + '/openapi.json').json()
    front, kitchen = login('front1'), login('kitchen1')
    def conforms(response, model):
        assert response.status_code < 300, response.text
        validate(response.json(), {'$ref': '#/components/schemas/' + model, 'components': schema['components']})
        return response.json()
    table = next(t for t in httpx.get(A + '/tables', headers=front).json() if not t['session_id'])
    opened = conforms(httpx.post(A + f"/tables/{table['id']}/sessions", headers=front), 'OpenSessionResponse')
    sid = opened['id']
    link = httpx.get(A + f'/sessions/{sid}/link', headers=front).json()['url']
    token = link.split('t=')[1]
    customer = {'X-Session-Token': token}
    menu = httpx.get(A + '/menu').json()
    dish = next(i for c in menu['categories'] for i in c['items'] if i['name'] == 'กะเพรา')
    def place():
        return conforms(httpx.post(A + '/orders', headers=customer, json={'items':[{
            'menu_item_id': dish['id'], 'quantity':1, 'option_ids':opts(dish,'เผ็ดกลาง')}]}), 'CreateOrderResponse')['items'][0]['order_item_id']
    try:
        iid = place()
        conforms(httpx.post(A + f'/order-items/{iid}/cancel', headers=customer, json={}), 'ItemStatusResponse')
        iid = place()
        conforms(httpx.post(A + f'/order-items/{iid}/claim', headers=kitchen), 'ItemStatusResponse')
        conforms(httpx.patch(A + f'/order-items/{iid}/status', headers=kitchen, json={'status':'ready'}), 'ItemStatusResponse')
        conforms(httpx.patch(A + f'/order-items/{iid}/status', headers=front, json={'status':'served'}), 'ItemStatusResponse')
        conforms(httpx.post(A + f'/sessions/{sid}/pay', headers=front, json={'method':'cash'}), 'ReceiptResponse')
        assert httpx.get(A + '/sessions/current', headers=customer).status_code == 401
        with pytest.raises(InvalidStatus) as denied:
            with connect(WS + f'/ws?channel=session:{sid}&token={token}'):
                pytest.fail('Closed QR must not establish a WebSocket')
        assert denied.value.response.status_code == 403
    finally:
        httpx.post(A + f'/sessions/{sid}/close-empty', headers=front)


def test_disabled_staff_jwt_cannot_open_ws():
    owner = login('owner')
    name = 'contract_' + uuid.uuid4().hex[:10]
    created = httpx.post(A + '/admin/users', headers=owner, json={
        'username':name,'password':'contract-demo-only','full_name':'Contract test','role':'kitchen'})
    assert created.status_code == 201
    uid = created.json()['id']
    try:
        headers = login(name,'contract-demo-only')
        assert httpx.delete(A + f'/admin/users/{uid}', headers=owner).status_code == 200
        assert httpx.get(A + '/kitchen/queue', headers=headers).status_code == 401
        with pytest.raises(InvalidStatus) as denied:
            with connect(WS + '/ws?channel=kitchen&token=' + headers['Authorization'][7:]):
                pytest.fail('Disabled user must not establish a WebSocket')
        assert denied.value.response.status_code == 403
    finally:
        httpx.delete(A + f'/admin/users/{uid}', headers=owner)
