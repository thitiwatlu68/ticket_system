"""Export reproducible contracts from the running code and PostgreSQL catalog, never business rows."""
import argparse
import json
from app import db
from app.main import app


def database_contract():
    db.open_pool()
    try:
        return {
            'tables': db.all_("SELECT tablename AS name FROM pg_tables WHERE schemaname='public' ORDER BY tablename"),
            'columns': db.all_("""SELECT c.relname AS table_name, a.attname AS name,
                format_type(a.atttypid,a.atttypmod) AS type, a.attnotnull AS not_null,
                pg_get_expr(d.adbin,d.adrelid) AS default_value
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                JOIN pg_attribute a ON a.attrelid=c.oid
                LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
                WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
                ORDER BY c.relname,a.attnum"""),
            'constraints': db.all_("""SELECT c.relname AS table_name, k.conname AS name, k.contype AS type,
                pg_get_constraintdef(k.oid) AS definition FROM pg_constraint k
                JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' ORDER BY c.relname,k.conname"""),
            'indexes': db.all_("SELECT tablename AS table_name,indexname AS name,indexdef AS definition FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname"),
            'enums': db.all_("""SELECT t.typname AS name, array_agg(e.enumlabel ORDER BY e.enumsortorder) AS values
                FROM pg_type t JOIN pg_enum e ON e.enumtypid=t.oid JOIN pg_namespace n ON n.oid=t.typnamespace
                WHERE n.nspname='public' GROUP BY t.typname ORDER BY t.typname"""),
            'views': db.all_("SELECT viewname AS name,definition FROM pg_views WHERE schemaname='public' ORDER BY viewname"),
            'triggers': db.all_("""SELECT c.relname AS table_name,t.tgname AS name,pg_get_triggerdef(t.oid) AS definition
                FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY t.tgname"""),
        }
    finally:
        db.close_pool()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('kind', choices=['openapi', 'database'])
    args = parser.parse_args()
    print(json.dumps(app.openapi() if args.kind == 'openapi' else database_contract(), ensure_ascii=False, indent=2, default=str))
