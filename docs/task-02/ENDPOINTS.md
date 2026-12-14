# Endpoint inventory / สิทธิ์ปัจจุบัน

สร้างจาก OpenAPI และ dependency ของ routes จริง; รายละเอียด request/response อยู่ openapi-current.json

| Method | Path | Roles | เงื่อนไขพิเศษ |
|---|---|---|---|
| POST | `/api/v1/auth/login` | public | — |
| GET | `/api/v1/menu` | public | — |
| GET | `/api/v1/table-entry/{table_no}` | public | — |
| GET | `/api/v1/sessions/current` | customer | — |
| POST | `/api/v1/orders` | customer, front_staff | — |
| POST | `/api/v1/order-items/{item_id}/cancel` | customer, front_staff, owner | — |
| POST | `/api/v1/sessions/current/request-bill` | customer | — |
| POST | `/api/v1/sessions/current/member` | customer | legacy / deprecated |
| GET | `/api/v1/sessions/{session_id}/link` | front_staff, owner | — |
| GET | `/api/v1/tables/{table_id}/link` | front_staff, owner | — |
| GET | `/api/v1/tables` | front_staff, owner | — |
| GET | `/api/v1/front/board` | front_staff, owner | — |
| GET | `/api/v1/sessions/{session_id}` | front_staff, owner | — |
| POST | `/api/v1/tables/{table_id}/sessions` | front_staff | — |
| POST | `/api/v1/sessions/takeaway` | front_staff | — |
| POST | `/api/v1/sessions/{session_id}/pay` | front_staff | — |
| GET | `/api/v1/sessions/{session_id}/receipt` | front_staff, owner | — |
| POST | `/api/v1/sessions/{session_id}/close-empty` | front_staff, owner | — |
| GET | `/api/v1/kitchen/queue` | front_staff, kitchen, owner | — |
| POST | `/api/v1/order-items/{item_id}/claim` | kitchen | — |
| PATCH | `/api/v1/order-items/{item_id}/status` | front_staff, kitchen, owner | {"ready": ["kitchen", "owner"], "served": ["front_staff", "owner"]} |
| PATCH | `/api/v1/menu-items/{item_id}/availability` | kitchen, owner | — |
| GET | `/api/v1/ingredients` | front_staff, kitchen, owner | — |
| PATCH | `/api/v1/ingredients/{ing_id}/status` | kitchen, owner | — |
| GET | `/api/v1/settings` | front_staff, kitchen, owner | — |
| GET | `/api/v1/admin/users` | owner | — |
| POST | `/api/v1/admin/users` | owner | — |
| PUT | `/api/v1/admin/users/{uid}` | owner | — |
| DELETE | `/api/v1/admin/users/{uid}` | owner | — |
| GET | `/api/v1/admin/tables` | owner | — |
| POST | `/api/v1/admin/tables` | owner | — |
| PUT | `/api/v1/admin/tables/{tid}` | owner | — |
| DELETE | `/api/v1/admin/tables/{tid}` | owner | — |
| GET | `/api/v1/admin/menu` | owner | — |
| POST | `/api/v1/admin/categories` | owner | — |
| PUT | `/api/v1/admin/categories/{cid}` | owner | — |
| DELETE | `/api/v1/admin/categories/{cid}` | owner | — |
| POST | `/api/v1/admin/menu-items` | owner | — |
| PUT | `/api/v1/admin/menu-items/{mid}` | owner | — |
| DELETE | `/api/v1/admin/menu-items/{mid}` | owner | — |
| POST | `/api/v1/admin/menu-items/{mid}/option-groups` | owner | — |
| PUT | `/api/v1/admin/option-groups/{gid}` | owner | — |
| DELETE | `/api/v1/admin/option-groups/{gid}` | owner | — |
| POST | `/api/v1/admin/option-groups/{gid}/options` | owner | — |
| PUT | `/api/v1/admin/options/{oid}` | owner | — |
| GET | `/api/v1/admin/ingredients` | owner | — |
| POST | `/api/v1/admin/ingredients` | owner | — |
| PUT | `/api/v1/admin/ingredients/{iid}` | owner | — |
| DELETE | `/api/v1/admin/ingredients/{iid}` | owner | — |
| GET | `/api/v1/admin/expense-categories` | owner | — |
| POST | `/api/v1/admin/expense-categories` | owner | — |
| GET | `/api/v1/admin/expenses` | owner | — |
| POST | `/api/v1/admin/expenses` | owner | — |
| DELETE | `/api/v1/admin/expenses/{eid}` | owner | — |
| PUT | `/api/v1/admin/settings` | owner | — |
| GET | `/api/v1/admin/orders` | owner | — |
| POST | `/api/v1/admin/order-items/{item_id}/override` | owner | — |
| POST | `/api/v1/admin/reset-demo` | owner | — |
| GET | `/api/v1/reports/sales-summary` | owner | — |
| GET | `/api/v1/reports/top-menus` | owner | — |
| GET | `/api/v1/reports/trends` | owner | — |
| GET | `/api/v1/reports/peak-hours` | owner | — |
| GET | `/api/v1/reports/today` | owner | — |
