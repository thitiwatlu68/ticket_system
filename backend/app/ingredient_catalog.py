"""Defaults used by schema upgrades and fresh demo data; owner-assigned categories win."""
CATEGORY_NAMES = ['เนื้อสัตว์', 'อาหารทะเล', 'ไข่', 'ผักและสมุนไพร', 'ข้าวและเส้น', 'เครื่องปรุง', 'เครื่องดื่ม', 'อื่นๆ']
DEFAULT_INGREDIENTS = {
    'เนื้อสัตว์': ['ไก่', 'หมูสับ', 'หมูกรอบ', 'เนื้อ'],
    'อาหารทะเล': ['กุ้ง', 'ปลาหมึก', 'ทะเลรวม'],
    'ไข่': ['ไข่ไก่', 'ไข่เป็ด'],
    'ผักและสมุนไพร': ['ใบกะเพรา', 'พริก', 'ผักกวางตุ้ง', 'คะน้า', 'ผักบุ้ง'],
    'ข้าวและเส้น': ['ข้าวสาร', 'ก๋วยเตี๋ยว/เส้น'],
    'เครื่องปรุง': ['น้ำมันพืช', 'น้ำปลา', 'น้ำตาล', 'เกลือ', 'ซีอิ๊ว'],
    'เครื่องดื่ม': ['น้ำดื่ม'],
}


def seed_ingredient_categories(cur):
    for order, name in enumerate(CATEGORY_NAMES, 1):
        cur.execute('INSERT INTO ingredient_categories(name,sort_order) VALUES (%s,%s) ON CONFLICT(name) DO NOTHING', (name,order*10))
    for category, names in DEFAULT_INGREDIENTS.items():
        cur.execute('UPDATE ingredients SET category_id=(SELECT id FROM ingredient_categories WHERE name=%s) WHERE category_id IS NULL AND name=ANY(%s)', (category,names))
    cur.execute("UPDATE ingredients SET category_id=(SELECT id FROM ingredient_categories WHERE name='อื่นๆ') WHERE category_id IS NULL")
