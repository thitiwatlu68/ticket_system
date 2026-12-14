"""Non-destructive, repeat-safe ingredient categories upgrade; no demo reset."""
from seed import connect
from app.ingredient_catalog import seed_ingredient_categories


def migrate():
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT pg_advisory_xact_lock(726032)')
        cur.execute('''CREATE TABLE IF NOT EXISTS ingredient_categories (
            id SERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE,
            sort_order INTEGER NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT TRUE)''')
        cur.execute('ALTER TABLE ingredients ADD COLUMN IF NOT EXISTS category_id INTEGER REFERENCES ingredient_categories(id)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_ingredients_category ON ingredients(category_id)')
        seed_ingredient_categories(cur)
    print('Ingredient categories ready; existing statuses, prices and orders preserved.')


if __name__ == '__main__':
    migrate()
