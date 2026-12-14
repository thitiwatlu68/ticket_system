# Smart Order contracts

เอกสารสัญญาระบบฉบับปัจจุบัน: [TASK-02](docs/task-02/README.md)

- Runtime: [REST API](docs/task-02/API.md), [OpenAPI current](docs/task-02/openapi-current.json), [WebSocket](docs/task-02/WEBSOCKET.md)
- Data: [ERD](docs/task-02/ERD.md), [Data Dictionary / constraints](docs/task-02/DATA_DICTIONARY.md)
- Access: [RBAC](docs/task-02/RBAC.md), [Endpoint inventory](docs/task-02/ENDPOINTS.md)
- Future design: [Target workflows](docs/task-02/TARGET_DESIGN.md), [OpenAPI target — planned](docs/task-02/openapi-target.json)

ข้อ D1–D6 ในหัว db/schema.sql หมายถึงสถานะรายจาน / รอบบิล / ราคาสnapshot / เวลามี timezone / takeaway ตามโครงสร้างเดิม รายละเอียดและความต่างของแบบใหม่อยู่ในชุดนี้ ไม่ใช้คำอธิบายหัว schema เป็นการยืนยันว่าฟังก์ชัน target ถูกพัฒนาแล้ว
