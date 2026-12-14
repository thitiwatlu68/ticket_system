# TASK-02 — ชุดออกแบบระบบ Smart Order

จัดทำในเครื่อง 12 ธันวาคม 2026 • [Issue #3](https://github.com/smartorderproject/smart_order/issues/3) • ผู้รับผิดชอบตาม Issue: ฐิติวัฒน์ / เบญจมาศ

**สถานะชิ้นงาน:** ออกแบบและตรวจทางเทคนิคครบ 4 ส่วนแล้ว และผู้ใช้ยืนยันรับสรุปแบบเป้าหมายเมื่อ 12 ธันวาคม 2026 (USER_ACCEPTANCE.json); **สถานะปิด Issue:** ยังรอผลทบทวนร่วมกันและแนบชิ้นงานตาม checklist ข้อสุดท้าย ไม่ได้อ้างว่าสมาชิกทีมลงนามแล้ว และไม่ได้แก้ GitHub

## เปิดอ่านตามลำดับ

| ชิ้นงาน | ไฟล์ | เนื้อหา |
|---|---|---|
| สถาปัตยกรรม | [ARCHITECTURE.md](ARCHITECTURE.md) | ยืนยัน Django + FastAPI + WebSocket + PostgreSQL, 4 actors, component/sequence diagrams, deployment และข้อจำกัด |
| ERD | [ERD.md](ERD.md), [ภาพเต็ม Mermaid](erd-current.mmd) | ความสัมพันธ์จริง แยกรอบบิล/จานอาหาร/หลังร้านให้อ่านง่าย |
| Data Dictionary / 3NF | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | ครบ 21 ตาราง / 127 คอลัมน์ รวม PK/FK/NULL/default/constraints/indexes/views/trigger และเหตุผล 3NF |
| เทียบ dev | [DEV_COMPARISON.md](DEV_COMPARISON.md) | source blob และ snapshot จาก dev, diff กับ local, การเพิ่มส่วนหลังร้านและแท็กวัตถุดิบ |
| RBAC | [RBAC.md](RBAC.md), [ENDPOINTS.md](ENDPOINTS.md) | สิทธิ์อ่าน/เขียนทุก route, ข้ามโต๊ะ/ผิดสิทธิ์, อายุ JWT/QR และการหมดสิทธิ์ |
| REST | [API.md](API.md), [openapi-current.json](openapi-current.json) | authentication, request/response/error ของเปิดโต๊ะ สั่ง รับงาน ยกเลิก ปิดบิล พร้อม JSON contract ที่ตรวจรูปแบบแล้ว |
| WebSocket | [WEBSOCKET.md](WEBSOCKET.md) | channel, credentials, event payload, destinations, reconnect และข้อจำกัด |
| แบบ Figma รุ่นถัดไป | [TARGET_DESIGN.md](TARGET_DESIGN.md), [openapi-target.json](openapi-target.json) | โครงสร้าง 3NF สำหรับรอตรวจรับเงิน/รับบางส่วน/รอเคลียร์/ย้ายรวมแยกบิล; ระบุ planned ชัดเจน |
| หลักฐาน/ส่งต่อ | [VALIDATION.md](VALIDATION.md), [REVIEW.md](REVIEW.md) | ผลตรวจอัตโนมัติ ข้อค้นพบที่แก้แล้ว และรายการที่ทีมต้องทบทวนก่อนส่ง #5/#6 |

ใน VS Code เปิดไฟล์ Markdown แล้วใช้ Open Preview เพื่ออ่าน; [ภาพ Architecture แบบ SVG](architecture-current.svg) เปิดดูได้ทันที; Mermaid source สามารถนำเข้าเครื่องมือ Mermaid ที่รองรับ erDiagram/sequenceDiagram ได้ ข้อมูล JSON ในชุดนี้เป็น schema/metadata ไม่ใช่ business rows หรือ secret จริง

## เกณฑ์ตรวจรับจาก Issue #3

| เกณฑ์ | ผลงานที่ตรวจได้ | สถานะ |
|---|---|---|
| Architecture / framework / 4 roles | ARCHITECTURE.md | จัดทำและตรวจเทียบ code แล้ว |
| ERD 3NF / dictionary / เทียบ dev / PK FK constraints หลังร้าน | ERD.md, DATA_DICTIONARY.md, DEV_COMPARISON.md | จัดทำและตรวจ catalog แล้ว |
| RBAC / read-write / deny / QR expiry | RBAC.md, ENDPOINTS.md + integration tests | จัดทำและตรวจกรณีหลักแล้ว |
| OpenAPI / core operations / WS | API.md, JSON contracts, WEBSOCKET.md | ตรวจรูปแบบและ response จริงแล้ว |
| แนบลิงก์และผลทบทวนร่วมกันก่อนส่ง #5/#6 | REVIEW.md | เตรียมชุดส่งต่อแล้ว; รอคนในทีมทบทวนจริง/แนบ GitHub |

การผ่าน test ไม่ใช่การลงนามของทีม และ endpoint ใน target contract ไม่ใช่ API ที่เปิดใช้งานแล้ว

## สร้างชิ้นงานซ้ำ

จากรากโปรเจกต์ (PowerShell):

```powershell
docker compose up -d
docker compose exec -T backend python export_contract.py database | Set-Content docs/task-02/database-current.json -Encoding utf8
docker compose exec -T backend python export_contract.py openapi | Set-Content docs/task-02/openapi-current.json -Encoding utf8
python scripts/build_task02.py
python scripts/build_task02_target.py
python scripts/render_task02_architecture.py
```

snapshot `dev-schema-reference.sql` และ `dev-schema-source.json` เก็บไว้สำหรับ baseline ของรอบตรวจนี้ ไม่ fetch/เขียนทับอัตโนมัติเมื่อ generate ใหม่; หากเปลี่ยน baseline ต้องบันทึก blob ใหม่อย่างชัดเจน

## ทดสอบ

ใช้ฐานเดโมเท่านั้น ชุด integration สร้างรอบ/รายการ/ประวัติทดสอบจริง:

```powershell
docker compose exec -T backend python -m pip install -r requirements-dev.txt
docker compose exec -T backend python -m pytest tests -q
docker compose exec -T frontend python manage.py test pages
```

backend 34 ข้อ + Django 8 ข้อผ่านในรอบนี้ รายละเอียดคำสั่งและผลอยู่ VALIDATION.md; validator เป็น dependency สำหรับงานทดสอบ ไม่เพิ่มใน production requirements
