"""Build documentation from exported schema/API metadata; no database mutations."""
import difflib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'task-02'
data = json.loads((OUT / 'database-current.json').read_text(encoding='utf-8-sig'))
api = json.loads((OUT / 'openapi-current.json').read_text(encoding='utf-8-sig'))

PURPOSE = {
    'users': 'บัญชีพนักงาน บทบาท และสถานะใช้งาน', 'tables': 'ข้อมูลโต๊ะจริง ไม่ใช่รอบบิล',
    'table_sessions': 'รอบให้บริการหนึ่งครั้ง; รวมยอดออเดอร์หลายครั้งในรอบเดียว',
    'categories': 'หมวดอาหาร', 'menu_items': 'เมนูและราคาฐานปัจจุบัน',
    'menu_option_groups': 'กฎกลุ่มตัวเลือกของเมนู: บังคับ/จำนวนสูงสุด',
    'menu_options': 'ตัวเลือกและราคาเพิ่ม พร้อม FK ไปวัตถุดิบเมื่อเกี่ยวข้อง',
    'orders': 'การส่งออเดอร์หนึ่งครั้งในรอบบิล', 'order_items': 'จานอาหาร: snapshot ราคาและสถานะรายจาน',
    'order_item_options': 'ตัวเลือกที่ลูกค้าสั่งและราคา ณ ตอนสั่ง',
    'order_status_logs': 'ประวัติการเปลี่ยนสถานะและผู้กระทำ', 'payments': 'ยืนยันรับเงินจริง; รุ่นปัจจุบันหนึ่งครั้งต่อรอบ',
    'receipts': 'ใบเสร็จหลังรับเงิน; หนึ่งใบต่อรอบ', 'app_settings': 'การตั้งค่า key/value ที่เจ้าของปรับได้',
    'members': 'LEGACY สมาชิก/PDPA; ตัดออกจากแบบเป้าหมาย', 'point_logs': 'LEGACY ประวัติแต้ม; ตัดออกจากแบบเป้าหมาย',
    'expense_categories': 'หมวดค่าใช้จ่ายหลังร้าน', 'expenses': 'ค่าใช้จ่ายรายวันแบบภาพรวม',
    'ingredients': 'สถานะวัตถุดิบ ไม่เก็บจำนวนคงคลัง/ต้นทุนต่อสูตร',
    'availability_logs': 'ประวัติเปิด/ปิดเมนู ใช้นับความถี่ของหมด',
    'catalog_migrations': 'ตารางเทคนิค: migration catalog ที่รันแล้ว ไม่ใช่ข้อมูลธุรกิจ',
}
DESCR = dict(pair.split('=', 1) for pair in '''id=รหัสแถวที่ระบบกำหนด
amount=จำนวนเงินบาท
applied_at=เวลาที่ migration นี้สำเร็จ
availability=สถานะเปิดขายเมนู available/sold_out
bill_requested_at=เวลาที่ลูกค้าเรียกเช็กบิล
cancel_reason=เหตุผลการยกเลิกรายการ
cancelled_at=เวลายกเลิก
cancelled_by=ผู้ใช้ที่ยกเลิก; NULL เมื่อเป็นลูกค้า
category_id=หมวดอาหารหรือค่าใช้จ่ายตาม FK ของตาราง
changed_at=เวลาบันทึกการเปลี่ยนแปลง
changed_by=ผู้ใช้ที่เปลี่ยนสถานะ
claimed_by=ผู้ใช้ครัวที่รับทำ
closed_at=เวลาปิดรอบบิล
closed_by=ผู้ใช้ที่ปิดรอบบิล
cooking_at=เวลารับทำอาหาร
created_at=เวลาสร้างแถว
created_by=ผู้ใช้ที่บันทึกข้อมูล
description=คำอธิบายการตั้งค่า
display_name=ชื่อแสดงของสมาชิกเดิม
expense_date=วันที่ค่าใช้จ่ายตามปฏิทินร้าน
extra_price=ราคาเพิ่มต่อหน่วย; ใน order_item_options เป็น snapshot
from_status=สถานะก่อนเปลี่ยน; NULL สำหรับรายการสร้างใหม่
full_name=ชื่อแสดงของพนักงาน
group_id=กลุ่มตัวเลือกต้นสังกัด
ingredient_id=วัตถุดิบที่ควบคุมการเปิด/ปิดตัวเลือก; NULL หากไม่ผูก
is_active=เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก
is_required=ต้องเลือกตัวเลือกในกลุ่มนี้หรือไม่
issued_at=เวลาออกใบเสร็จ
item_name=ชื่อเมนู ณ เวลาสั่ง (snapshot)
key=คีย์การตั้งค่า
max_select=จำนวนตัวเลือกสูงสุดของกลุ่ม
member_id=สมาชิกเดิมที่ผูกกับรอบหรือประวัติแต้ม
menu_item_id=เมนูต้นทาง; ไม่ใช้ราคาปัจจุบันทับ snapshot
method=ช่องทางเงินสด cash หรือ QR qr
name=ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration
note=รายละเอียดเพิ่มเติมหรือหมายเหตุ
opened_at=เวลาเปิดรอบให้บริการ
opened_by=พนักงานที่เปิดรอบ
option_id=ตัวเลือกต้นทางที่อ้างอิง; snapshot ยังคงเก็บแยก
option_name=ชื่อตัวเลือก ณ เวลาสั่ง (snapshot)
order_id=ออเดอร์ที่เกิดจากการส่งหนึ่งครั้ง
order_item_id=รายการอาหารรายจานที่อ้างอิง
paid_at=เวลาที่พนักงานยืนยันรับเงิน
password_hash=รหัสผ่าน bcrypt hash; ไม่ส่งออก API
pdpa_consent_at=เวลายินยอมของสมาชิกเดิม
phone=เบอร์สมาชิกเดิม; ข้อมูลส่วนบุคคล
placed_by=พนักงานที่สั่งแทน; NULL เมื่อสั่งโดยลูกค้า
points=จำนวนแต้มในระบบเดิม
price=ราคาฐานเมนูปัจจุบัน หน่วยบาท
qr_token=capability secret ของรอบ; ไม่ใส่ใน log/รายงานทั่วไป
quantity=จำนวนจานต่อรายการ
ready_at=เวลาทำอาหารเสร็จ
reason=เหตุผลแก้สถานะ/ประวัติแต้ม
receipt_no=เลขใบเสร็จที่ไม่ซ้ำ
received_by=พนักงานผู้ยืนยันรับเงิน
role=บทบาท front_staff/kitchen/owner
seats=จำนวนที่นั่งของโต๊ะ
served_at=เวลาพนักงานกดเสิร์ฟ
session_id=รอบบิลที่อ้างอิง
sort_order=ลำดับแสดงหมวด
status=สถานะตาม enum ของตาราง (ดูส่วน enum)
table_id=โต๊ะจริงของรอบ; NULL สำหรับกลับบ้าน
table_no=เลขโต๊ะที่คนอ่าน เช่น T02
to_status=สถานะหลังเปลี่ยน
total_amount=ยอดรวมใบเสร็จ ณ เวลาออก
type=ชนิดรอบ dine_in/takeaway
unit=หน่วยแสดงวัตถุดิบ ไม่ใช่จำนวนคงคลัง
unit_price=ราคาฐานต่อจาน ณ เวลาสั่ง (snapshot)
updated_at=เวลาแก้ไขล่าสุด
updated_by=ผู้ใช้ที่แก้ไขล่าสุด
username=ชื่อบัญชีเข้าสู่ระบบ ไม่ซ้ำ
value=ค่าการตั้งค่าแบบข้อความ; API validate ชนิดก่อนเขียน'''.splitlines())


def write(name, value):
    (OUT / name).write_text(value, encoding='utf-8')


def table_columns(name):
    return [c for c in data['columns'] if c['table_name'] == name]


def constraints(name):
    return [c for c in data['constraints'] if c['table_name'] == name]


def keys_for(table, column):
    values = []
    for c in constraints(table):
        if c['type'] in ('p', 'u', 'f') and re.search(r'\(' + re.escape(column) + r'\)', c['definition']):
            values.append({'p': 'PK', 'u': 'UQ', 'f': 'FK'}[c['type']])
    return ','.join(values) or '—'


def make_erd(names):
    lines = ['erDiagram']
    for name in names:
        lines.append('  ' + name + ' {')
        for c in table_columns(name):
            kind = re.sub(r'[^a-zA-Z0-9_]', '_', c['type'])
            keys = keys_for(name,c['name']).replace('UQ', 'UK').replace('—', '')
            lines.append(f"    {kind} {c['name']} {keys}".rstrip())
        lines.append('  }')
    for c in data['constraints']:
        if c['table_name'] not in names or c['type'] != 'f':
            continue
        match = re.search(r'FOREIGN KEY \((\w+)\) REFERENCES (\w+)\((\w+)\)', c['definition'])
        if not match or match[2] not in names:
            continue
        col = next(x for x in table_columns(c['table_name']) if x['name'] == match[1])
        parent = '||' if col['not_null'] else '|o'
        unique = any(x['type'] in ('p', 'u') and x['definition'] == f"UNIQUE ({match[1]})" for x in constraints(c['table_name']))
        child = 'o|' if unique else 'o{'
        lines.append(f'  {match[2]} {parent}--{child} {c["table_name"]} : "{match[1]}"')
    return '\n'.join(lines) + '\n'


def main():
    lines = ['# Data Dictionary — โครงสร้างฐานข้อมูลปัจจุบัน', '',
             f"สร้างจาก PostgreSQL catalog: {len(data['tables'])} ตาราง / {len(data['columns'])} คอลัมน์ รวมตาราง legacy และตารางเทคนิค ไม่ export แถวข้อมูลธุรกิจ", '',
             'ชื่อ/ชนิด/NULL/default/PK/FK/unique/check/index มาจาก `database-current.json` โดยตรง SQL อ้างอิงคือ `db/schema.sql` + migration ตัวเลือกวัตถุดิบ', '',
             'เงิน NUMERIC เก็บเป็นบาท; เวลา TIMESTAMPTZ เก็บ instant และแสดง Asia/Bangkok; FK ที่ไม่ระบุ ON DELETE ใช้ NO ACTION; CASCADE ที่มีจริงแสดงใน constraints ด้านล่าง', '', '## ENUM', '', '| ชนิด | ค่า |', '|---|---|']
    for enum in data['enums']:
        lines.append(f"| {enum['name']} | {', '.join(enum['values'])} |")
    for table in data['tables']:
        name = table['name']
        lines.extend(['', f'## {name}', '', PURPOSE[name], '', '| Column | Type | NULL? | Default | Keys | ความหมาย |', '|---|---|---|---|---|---|'])
        for c in table_columns(name):
            description = DESCR[c['name']]
            if name in ('members', 'point_logs') or (name == 'table_sessions' and c['name'] == 'member_id'):
                description += ' (legacy)'
            lines.append(f"| {c['name']} | {c['type']} | {'ไม่' if c['not_null'] else 'ได้'} | `{c['default_value'] or '—'}` | {keys_for(name,c['name'])} | {description} |")
        lines.extend(['', 'Constraints:', ''])
        lines += [f"- `{c['name']}` — `{c['definition']}`" for c in constraints(name)]
        lines.extend(['', 'Indexes:', ''])
        lines += [f"- `{c['definition']}`" for c in data['indexes'] if c['table_name'] == name]
    lines.extend(['', '## Views และ Trigger', ''])
    for view in data['views']:
        lines.extend([f"### {view['name']}", '', '```sql', view['definition'].strip(), '```', ''])
    lines += [f"- `{t['definition']}`" for t in data['triggers']]
    lines += ['', 'Transition trigger อนุญาต pending→cooking→ready→served และ pending→cancelled; owner override ใช้ SET LOCAL app.allow_override พร้อม service บันทึกเหตุผล ไม่ใช่สิทธิ์ของผู้ใช้ DB ทั่วไปที่ควรเปิดให้ client เข้าถึง', '',
              '## ผลตรวจ 3NF', '',
              '- 1NF: หนึ่งจาน/กลุ่มตัวเลือก/ตัวเลือก/บันทึกสถานะต่อหนึ่งแถว ไม่เก็บรายชื่อวัตถุดิบแบบ comma-separated ในตารางธุรกิจ; string_agg/json_agg เป็น read projection เท่านั้น',
              '- 2NF: ตารางธุรกิจปัจจุบันมี single-column PK ค่าที่ไม่ใช่ key ขึ้นกับทั้ง key ไม่มี partial dependency ของ composite key',
              '- 3NF: แยกหมวด โต๊ะ ผู้ใช้ เมนู กลุ่มตัวเลือก วัตถุดิบ และค่าใช้จ่ายออกจาก transaction ไม่คัดลอกชื่อพนักงาน/หมวดลงทุกออเดอร์',
              '- Snapshot ไม่ใช่การ cache master: item_name/unit_price และ option_name/extra_price หมายถึงข้อตกลง ณ เวลาสั่ง จึงไม่ถูกกำหนดโดย menu_item_id/option_id ปัจจุบันเพียงอย่างเดียว ประวัติต้องไม่ถูก update ตาม master',
              '- line_total/session total คำนวณผ่าน views ไม่เขียนยอดสะสมซ้ำที่ต้อง sync; receipt.total_amount คือเอกสารออกแล้ว เก็บเพื่อยืนยัน ณ เวลาออก',
              '- payments UNIQUE(session_id) และ receipts UNIQUE(session_id) เป็น cardinality ของรุ่นเดิม ไม่รองรับ partial payment; แบบใหม่ต้องเปลี่ยนเป็น bill 1:N payments ตาม TARGET_DESIGN',
              '- `app_settings.value` เป็น key/value ที่ API รู้ชนิด มี validation ใน SettingsIn; ไม่ใช้ตารางนี้เก็บรายการธุรกิจหลายค่า',
              '- schema นี้ผ่านการทบทวนเชิงโครงสร้างโดยผู้ช่วย ยังรอทีมยืนยัน functional dependencies/ความหมายธุรกิจตาม REVIEW.md', '']
    write('DATA_DICTIONARY.md', '\n'.join(lines))
    all_names = [t['name'] for t in data['tables']]
    core = ['tables', 'table_sessions', 'users', 'orders', 'order_items', 'order_item_options', 'payments', 'receipts']
    catalog = ['users', 'categories', 'menu_items', 'menu_option_groups', 'menu_options', 'ingredients', 'availability_logs', 'expense_categories', 'expenses', 'order_status_logs', 'order_items']
    write('erd-current.mmd', make_erd(all_names))
    write('ERD.md', '# ER Diagram — ปัจจุบัน\n\nความสัมพันธ์จาก FK จริง ดู [Data Dictionary](DATA_DICTIONARY.md) สำหรับทุกคอลัมน์/constraint แยกภาพเพื่ออ่านง่าย ภาพเต็มคือ `erd-current.mmd`\n\n## รอบบิลและรายการอาหาร\n\n```mermaid\n'+make_erd(core)+'```\n\n## เมนู วัตถุดิบ ประวัติ และหลังร้าน\n\n```mermaid\n'+make_erd(catalog)+'```\n\n`table_sessions.member_id` → `members` และ `point_logs` เป็น legacy; `app_settings` และ `catalog_migrations` เป็น key/value ที่ไม่มี FK ภาพเต็มรวมทั้งหมด\n\nการอ่าน: วงกลมหมายถึง optional และขาอีกาคือหลายแถว; FK NULL แสดงว่า parent เป็น optional. โต๊ะหนึ่งมีหลายรอบย้อนหลัง แต่มีรอบที่ยังไม่ปิดได้เพียงหนึ่งรอบจาก partial unique index\n')
    remote = (OUT/'dev-schema-reference.sql').read_text(encoding='utf-8-sig')
    local = (ROOT/'db/schema.sql').read_text(encoding='utf-8-sig')
    write('dev-local-schema.diff', ''.join(difflib.unified_diff(remote.splitlines(True), local.splitlines(True), fromfile='dev/db/schema.sql', tofile='local/db/schema.sql')))
    remote_tables = set(re.findall(r'CREATE TABLE (\w+)', remote))
    local_tables = set(re.findall(r'CREATE TABLE (\w+)', local))
    meta = json.loads((OUT/'dev-schema-source.json').read_text(encoding='utf-8-sig'))
    write('DEV_COMPARISON.md', f'''# เทียบฐานสาขา dev กับ local

Source: [{meta['path']} บน dev]({meta['url']}) / blob `{meta['blob_sha']}`

เก็บ snapshot ไว้ `dev-schema-reference.sql`; diff เต็มอยู่ `dev-local-schema.diff` จึงตรวจซ้ำได้แม้ dev เปลี่ยนในอนาคต ไม่ได้แก้ไฟล์บน GitHub

- dev มี {len(remote_tables)} ตารางใน schema.sql; local schema มี {len(local_tables)} ตาราง
- ตารางเพิ่มใน local schema: {', '.join(sorted(local_tables-remote_tables))}
- ตารางที่หายจาก local schema: {', '.join(sorted(remote_tables-local_tables)) or 'ไม่มี'}
- `menu_options.ingredient_id` เพิ่ม FK ไป `ingredients` ใน local; ทำให้เปิด/ปิดวัตถุดิบกระทบตัวเลือกจริง
- `table_sessions.member_id`, stock_status, ค่าใช้จ่าย/ประวัติของหมด และ indexes/reporting เป็นส่วนต่อเติมจากเดโม v2
- live DB มี `catalog_migrations` เพิ่มจาก migration script จึงมีจำนวนตารางต่างจาก schema.sql อีกหนึ่งตาราง
- schema dev ยังไม่มีส่วนหลังร้านและแท็กวัตถุดิบครบตาม acceptance ของ Issue #3; Data Dictionary จึงอธิบาย local ที่เพิ่มแล้ว พร้อมเปิดเผยความต่างแทนการอ้างว่าตรง dev ทุกบรรทัด
- แบบเป้าหมายตัด loyalty, เปลี่ยนวัตถุดิบเป็นเปิด/ปิด, แยกรอบให้บริการออกจากบิล และรองรับ partial/merge/split/move/clear เป็นงานออกแบบใน TARGET_DESIGN ไม่ได้แก้ schema dev โดยอัตโนมัติ
''')
    rows = ['# Endpoint inventory / สิทธิ์ปัจจุบัน', '', 'สร้างจาก OpenAPI และ dependency ของ routes จริง; รายละเอียด request/response อยู่ openapi-current.json', '', '| Method | Path | Roles | เงื่อนไขพิเศษ |', '|---|---|---|---|']
    for path, operations in api['paths'].items():
        for method, op in operations.items():
            if method not in ('get','post','put','patch','delete'):
                continue
            condition = json.dumps(op.get('x-role-conditions', {}), ensure_ascii=False) if op.get('x-role-conditions') else ('legacy / deprecated' if op.get('deprecated') else '—')
            rows.append(f"| {method.upper()} | `{path}` | {', '.join(op['x-roles'])} | {condition} |")
    write('ENDPOINTS.md', '\n'.join(rows)+'\n')
    print('Generated dictionary, ERD, dev comparison, endpoint inventory.')


if __name__ == '__main__':
    main()
