"""OpenAPI metadata for the running API, without adding unimplemented endpoints."""
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field


class ApiErrorResponse(BaseModel):
    detail: str
    code: str


class OpenSessionResponse(BaseModel):
    id: int
    status: str
    opened_at: str
    table_no: str | None = None


class CreatedItem(BaseModel):
    order_item_id: int
    item_name: str
    quantity: int


class CreateOrderResponse(BaseModel):
    order_id: int
    session_id: int
    table_no: str | None
    type: str
    items: list[CreatedItem]


class ItemStatusResponse(BaseModel):
    order_item_id: int
    session_id: int
    status: str
    by: str


class ReceiptItem(BaseModel):
    item_name: str
    quantity: int
    unit_price: float
    line_total: float
    options: str


class ReceiptResponse(BaseModel):
    receipt_no: str
    total_amount: float
    issued_at: str
    method: str
    paid_at: str
    cashier: str | None
    table_no: str | None
    type: str
    session_id: int
    items: list[ReceiptItem]
    shop_name: str
    points_earned: int = Field(description='Legacy demo field; removed in target design')


CORE = {
    ('POST', '/api/v1/tables/{table_id}/sessions'): (OpenSessionResponse, '201', 'เปิดรอบบิลใหม่; 409 TABLE_BUSY เมื่อมีรอบที่ยังไม่ปิด'),
    ('POST', '/api/v1/orders'): (CreateOrderResponse, '201', 'เลือกวัตถุดิบอย่างน้อยหนึ่งอย่างตามกลุ่มที่บังคับ; เซิร์ฟเวอร์คำนวณราคาจาก snapshot; transaction ทั้งออเดอร์'),
    ('POST', '/api/v1/order-items/{item_id}/claim'): (ItemStatusResponse, '200', 'ครัวรับรายการ pending เป็น cooking; สถานะรายจาน; ไม่บังคับ FIFO ใน API'),
    ('POST', '/api/v1/order-items/{item_id}/cancel'): (ItemStatusResponse, '200', 'ยกเลิกได้เฉพาะ pending; ลูกค้าเฉพาะรอบบิลตนเอง; พนักงาน/เจ้าของต้องระบุเหตุผล'),
    ('POST', '/api/v1/sessions/{session_id}/pay'): (ReceiptResponse, '200', 'พนักงานยืนยันรับเงินจริง เงินสดหรือ QR; ยังไม่เชื่อมธนาคาร; เดโมปัจจุบันรับเต็มยอดและปิดบิลทันที'),
}


def dependency_roles(dependant):
    for dep in dependant.dependencies:
        call = dep.call
        if call.__name__ == 'customer_session':
            return ['customer']
        if call.__name__ == 'dep':
            for cell in call.__closure__ or ():
                value = cell.cell_contents
                if isinstance(value, tuple) and value and all(isinstance(v, str) for v in value):
                    return list(value)
        roles = dependency_roles(dep)
        if roles:
            return roles
    return []


def build_openapi(app, routers):
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version='0.2.0', routes=app.routes,
                         description='TASK-02 current implementation contract. Target-only workflows are in docs/task-02/openapi-target.json.')
    components = schema.setdefault('components', {})
    models = components.setdefault('schemas', {})
    components['securitySchemes'] = {
        'StaffJWT': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT', 'description': 'HS256 JWT, 12 hours; HTTP reloads current active role from users'},
        'CustomerSession': {'type': 'apiKey', 'in': 'header', 'name': 'X-Session-Token', 'description': 'QR token for one open table_session; revoked on close; no clock TTL'},
    }
    models['ApiErrorResponse'] = ApiErrorResponse.model_json_schema()
    for model, _, _ in CORE.values():
        body = model.model_json_schema(ref_template='#/components/schemas/{model}')
        models.update(body.pop('$defs', {}))
        models[model.__name__] = body
    for route in [route for router in routers for route in router.routes]:
        if not isinstance(route, APIRoute) or not route.include_in_schema:
            continue
        for method in route.methods:
            operation = schema['paths'][route.path][method.lower()]
            roles = dependency_roles(route.dependant)
            if route.endpoint.__name__ == 'create_order':
                roles = ['customer', 'front_staff']
            elif route.endpoint.__name__ == 'cancel_item':
                roles = ['customer', 'front_staff', 'owner']
            operation['x-roles'] = roles or ['public']
            operation['x-implementation'] = 'implemented'
            operation['security'] = ([{'CustomerSession': []}] if roles == ['customer'] else
                                     ([{'StaffJWT': []}, {'CustomerSession': []}] if 'customer' in roles else
                                      ([{'StaffJWT': []}] if roles else [])))
            operation['parameters'] = [p for p in operation.get('parameters', [])
                                       if p.get('name', '').lower() not in ('authorization', 'x-session-token')]
            responses = operation['responses']
            responses.pop('422', None)  # The application translates Pydantic errors to HTTP 400.
            for code, description in [('400', 'Validation or business input error'), ('401', 'Missing/expired credential'),
                                      ('403', 'Role denied'), ('404', 'Resource not found or outside customer session'),
                                      ('409', 'Business state conflict'), ('500', 'Internal error')]:
                responses[code] = {'description': description, 'content': {'application/json': {
                    'schema': {'$ref': '#/components/schemas/ApiErrorResponse'}}}}
            if (method, route.path) in CORE:
                model, code, description = CORE[(method, route.path)]
                operation['description'] = description
                responses[code] = {'description': description, 'content': {'application/json': {
                    'schema': {'$ref': f'#/components/schemas/{model.__name__}'}}}}
            if route.path == '/api/v1/order-items/{item_id}/status':
                operation['x-role-conditions'] = {'ready': ['kitchen', 'owner'], 'served': ['front_staff', 'owner']}
            if route.path == '/api/v1/sessions/current/member':
                operation['deprecated'] = True
                operation['description'] = 'Legacy demo loyalty feature. Excluded from the approved target design.'
    app.openapi_schema = schema
    return schema
