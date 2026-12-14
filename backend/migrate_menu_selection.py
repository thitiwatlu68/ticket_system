"""One-time, repeat-safe catalog upgrade. Retains old orders and their price snapshots."""
from seed import connect
from menu_data import CATEGORIES, OPTION_GROUPS

LEGACY = ['กะเพราหมูสับ', 'กะเพราไก่', 'กะเพราหมูกรอบ', 'กะเพราทะเล',
          'ผัดพริกแกงหมู', 'คะน้าหมูกรอบ', 'ข้าวผัดหมู', 'ข้าวผัดไก่', 'ข้าวผัดกุ้ง',
          'ข้าวผัดปู', 'ผัดซีอิ๊วหมู', 'ราดหน้าหมู', 'ผัดไทยกุ้งสด', 'ผัดขี้เมาเส้นใหญ่']

def migrate():
    with connect() as conn, conn.cursor() as cur:
        cur.execute('ALTER TABLE menu_options ADD COLUMN IF NOT EXISTS ingredient_id INTEGER REFERENCES ingredients(id)')
        cur.execute('CREATE TABLE IF NOT EXISTS catalog_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())')
        cur.execute("SELECT pg_advisory_xact_lock(726031)")
        cur.execute("SELECT 1 FROM catalog_migrations WHERE name='select-ingredients-v1'")
        if cur.fetchone():
            align_categories(cur)
            print('Ingredient menu migration already applied.')
            return
        cur.execute('UPDATE menu_items SET is_active=FALSE WHERE name=ANY(%s)', (LEGACY,))
        for sort, (category, items) in enumerate(CATEGORIES, 1):
            cur.execute('INSERT INTO categories(name,sort_order) VALUES (%s,%s) ON CONFLICT(name) DO UPDATE SET sort_order=EXCLUDED.sort_order RETURNING id', (category,sort))
            cid = cur.fetchone()[0]
            for name, price, weight, keys in items:
                cur.execute('SELECT id FROM menu_items WHERE name=%s AND is_active ORDER BY id LIMIT 1', (name,))
                if cur.fetchone():
                    continue
                cur.execute('INSERT INTO menu_items(category_id,name,price) VALUES (%s,%s,%s) RETURNING id', (cid,name,price))
                mid = cur.fetchone()[0]
                for key in keys:
                    title, required, maximum, options = OPTION_GROUPS[key]
                    cur.execute('INSERT INTO menu_option_groups(menu_item_id,name,is_required,max_select) VALUES (%s,%s,%s,%s) RETURNING id', (mid,title,required,maximum))
                    gid = cur.fetchone()[0]
                    for label, extra in options:
                        iid = None
                        if key == 'protein':
                            cur.execute("INSERT INTO ingredients(name,unit) VALUES (%s,'รายการ') ON CONFLICT(name) DO UPDATE SET name=EXCLUDED.name RETURNING id", (label,))
                            iid = cur.fetchone()[0]
                        cur.execute('INSERT INTO menu_options(group_id,name,extra_price,ingredient_id) VALUES (%s,%s,%s,%s)', (gid,label,extra,iid))
        cur.execute("INSERT INTO catalog_migrations(name) VALUES ('select-ingredients-v1')")
        align_categories(cur)
    print('Ingredient menu migration applied; existing bills retained.')

def align_categories(cur):
    for category, items in CATEGORIES:
        cur.execute('UPDATE menu_items SET category_id=(SELECT id FROM categories WHERE name=%s) WHERE is_active AND name=ANY(%s)', (category, [item[0] for item in items]))

if __name__ == '__main__':
    migrate()
