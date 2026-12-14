"""รายงาน 4 แบบตามข้อ 4.2 (SQL เชิงพรรณนา) สำหรับ Dashboard เจ้าของร้าน
วันที่ทุกรายงานนับตามเวลาไทย (Asia/Bangkok)"""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..auth import require_roles
from ..db import all_
from ..util import jsonable, parse_range

router = APIRouter(prefix="/api/v1/reports")
OWNER = require_roles("owner")
BKK = "AT TIME ZONE 'Asia/Bangkok'"


def _rng(f, t, default=28):
    return parse_range(f, t, default)


@router.get("/sales-summary")
def sales_summary(date_from: Optional[str] = Query(default=None, alias="from"),
                  date_to: Optional[str] = Query(default=None, alias="to"), user=Depends(OWNER)):
    """รายงาน 1: ยอดขาย จำนวนบิล ยอดเฉลี่ยต่อบิล ค่าใช้จ่าย และกำไรเบื้องต้นรายวัน"""
    a, b = _rng(date_from, date_to)
    rows = all_("""
        WITH days AS (SELECT generate_series(%(a)s::date, %(b)s::date, '1 day')::date AS d),
        rev AS (SELECT (p.paid_at """ + BKK + """)::date AS d, COUNT(*) AS bills, SUM(p.amount) AS revenue
                FROM payments p WHERE (p.paid_at """ + BKK + """)::date BETWEEN %(a)s AND %(b)s GROUP BY 1),
        exp AS (SELECT expense_date AS d, SUM(amount) AS expenses FROM expenses
                WHERE expense_date BETWEEN %(a)s AND %(b)s GROUP BY 1)
        SELECT days.d AS date, COALESCE(rev.bills,0) AS bills, COALESCE(rev.revenue,0) AS revenue,
               COALESCE(exp.expenses,0) AS expenses
        FROM days LEFT JOIN rev ON rev.d=days.d LEFT JOIN exp ON exp.d=days.d ORDER BY days.d""",
        {"a": a, "b": b})
    for r in rows:
        r["avg_per_bill"] = round(float(r["revenue"]) / r["bills"], 2) if r["bills"] else 0
        r["profit"] = r["revenue"] - r["expenses"]
    bills = sum(r["bills"] for r in rows)
    revenue = sum(r["revenue"] for r in rows)
    expenses = sum(r["expenses"] for r in rows)
    by_cat = all_("""SELECT c.name AS category, SUM(e.amount) AS amount FROM expenses e
                     JOIN expense_categories c ON c.id=e.category_id
                     WHERE e.expense_date BETWEEN %s AND %s GROUP BY c.name ORDER BY amount DESC""", (a, b))
    by_method = all_("""SELECT method, COUNT(*) AS bills, SUM(amount) AS amount FROM payments
                        WHERE (paid_at """ + BKK + """)::date BETWEEN %s AND %s GROUP BY method""", (a, b))
    return jsonable({"from": a, "to": b, "days": rows, "by_expense_category": by_cat, "by_method": by_method,
                     "totals": {"bills": bills, "revenue": revenue, "expenses": expenses,
                                "avg_per_bill": round(float(revenue) / bills, 2) if bills else 0,
                                "profit": revenue - expenses}})


@router.get("/top-menus")
def top_menus(date_from: Optional[str] = Query(default=None, alias="from"),
              date_to: Optional[str] = Query(default=None, alias="to"), user=Depends(OWNER)):
    """รายงาน 2: อันดับเมนูตามจำนวนจานและยอดขาย (รวมเมนูที่ขายไม่ได้เลยในช่วงนั้น)"""
    a, b = _rng(date_from, date_to)
    rows = all_("""
        WITH agg AS (SELECT menu_item_id, SUM(quantity) AS qty, SUM(line_total) AS revenue
                     FROM v_order_item_amounts
                     WHERE status<>'cancelled' AND (created_at """ + BKK + """)::date BETWEEN %s AND %s
                     GROUP BY menu_item_id)
        SELECT m.id AS menu_item_id, m.name AS item_name, COALESCE(agg.qty,0)::int AS qty,
               COALESCE(agg.revenue,0) AS revenue
        FROM menu_items m LEFT JOIN agg ON agg.menu_item_id=m.id WHERE m.is_active OR agg.qty>0
        ORDER BY qty DESC, revenue DESC, m.id""", (a, b))
    by_rev = sorted(rows, key=lambda r: (-r["revenue"], r["menu_item_id"]))
    rank_rev = {r["menu_item_id"]: i + 1 for i, r in enumerate(by_rev)}
    for i, r in enumerate(rows):
        r["rank_qty"] = i + 1
        r["rank_revenue"] = rank_rev[r["menu_item_id"]]
    return jsonable({"from": a, "to": b, "items": rows})


@router.get("/trends")
def trends(date_from: Optional[str] = Query(default=None, alias="from"),
           date_to: Optional[str] = Query(default=None, alias="to"),
           top: int = Query(default=5, ge=1, le=15), user=Depends(OWNER)):
    """รายงาน 3: ค่าเฉลี่ยเคลื่อนที่ 7 วัน (SMA) ของเมนูขายดี + สถิติเมนูที่หมดบ่อย"""
    a, b = _rng(date_from, date_to)
    rows = all_("""
        WITH top AS (SELECT menu_item_id FROM v_order_item_amounts
                     WHERE status<>'cancelled' AND (created_at """ + BKK + """)::date BETWEEN %(a)s AND %(b)s
                     GROUP BY menu_item_id ORDER BY SUM(quantity) DESC, menu_item_id LIMIT %(n)s),
        days AS (SELECT generate_series(%(a)s::date, %(b)s::date, '1 day')::date AS d),
        daily AS (SELECT menu_item_id, (created_at """ + BKK + """)::date AS d, SUM(quantity) AS qty
                  FROM v_order_item_amounts
                  WHERE status<>'cancelled' AND (created_at """ + BKK + """)::date BETWEEN %(a)s AND %(b)s
                    AND menu_item_id IN (SELECT menu_item_id FROM top) GROUP BY 1,2),
        grid AS (SELECT t.menu_item_id, days.d FROM top t CROSS JOIN days)
        SELECT g.menu_item_id, m.name AS item_name, g.d AS date, COALESCE(daily.qty,0)::int AS qty,
               AVG(COALESCE(daily.qty,0)) OVER (PARTITION BY g.menu_item_id ORDER BY g.d
                    ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS sma7
        FROM grid g JOIN menu_items m ON m.id=g.menu_item_id
        LEFT JOIN daily ON daily.menu_item_id=g.menu_item_id AND daily.d=g.d
        ORDER BY g.menu_item_id, g.d""", {"a": a, "b": b, "n": top})
    series = {}
    for r in rows:
        s = series.setdefault(r["menu_item_id"], {"menu_item_id": r["menu_item_id"],
                                                  "item_name": r["item_name"], "points": []})
        s["points"].append({"date": r["date"], "qty": r["qty"], "sma7": round(float(r["sma7"]), 2)})
    for s in series.values():
        p = s["points"]
        s["trend"] = "flat"
        if len(p) >= 14:  # เทียบ SMA ล่าสุดกับ SMA เมื่อ 7 วันก่อน
            now, prev = p[-1]["sma7"], p[-8]["sma7"]
            if prev > 0 and now >= prev * 1.05:
                s["trend"] = "up"
            elif prev > 0 and now <= prev * 0.95:
                s["trend"] = "down"
    stockouts = all_("""SELECT m.id AS menu_item_id, m.name AS item_name, COUNT(*)::int AS sold_out_count
                        FROM availability_logs l JOIN menu_items m ON m.id=l.menu_item_id
                        WHERE l.status='sold_out' AND (l.changed_at """ + BKK + """)::date BETWEEN %s AND %s
                        GROUP BY m.id, m.name ORDER BY sold_out_count DESC, m.id""", (a, b))
    return jsonable({"from": a, "to": b, "series": list(series.values()), "stockouts": stockouts})


@router.get("/peak-hours")
def peak_hours(date_from: Optional[str] = Query(default=None, alias="from"),
               date_to: Optional[str] = Query(default=None, alias="to"), user=Depends(OWNER)):
    """รายงาน 4: ความหนาแน่นรายการอาหารที่เข้าคิวครัว แยกตามชั่วโมง (Peak / ปกติ / Off-peak)"""
    a, b = _rng(date_from, date_to)
    rows = all_("""
        SELECT EXTRACT(HOUR FROM created_at """ + BKK + """)::int AS hour, COUNT(*)::int AS items
        FROM order_items WHERE (created_at """ + BKK + """)::date BETWEEN %s AND %s GROUP BY 1""", (a, b))
    cnt = {r["hour"]: r["items"] for r in rows}
    n_days = (b - a).days + 1
    mx = max(cnt.values()) if cnt else 0
    hours = []
    for h in range(24):
        c = cnt.get(h, 0)
        level = "off_peak"
        if mx and c >= 0.7 * mx:
            level = "peak"
        elif mx and c >= 0.3 * mx:
            level = "normal"
        hours.append({"hour": h, "items": c, "avg_per_day": round(c / n_days, 2), "level": level})
    return jsonable({"from": a, "to": b, "days": n_days, "hours": hours})


@router.get("/today")
def today(user=Depends(OWNER)):
    """ตัวเลขสรุปวันนี้สำหรับหัว Dashboard"""
    from ..util import parse_range as pr
    d, _ = pr(None, None, 1)
    r = all_("""SELECT COUNT(*)::int AS bills, COALESCE(SUM(amount),0) AS revenue FROM payments
                WHERE (paid_at """ + BKK + """)::date=%s""", (d,))[0]
    q = all_("""SELECT COUNT(*) FILTER (WHERE status='pending')::int AS pending,
                       COUNT(*) FILTER (WHERE status='cooking')::int AS cooking,
                       COUNT(*) FILTER (WHERE status='ready')::int AS ready FROM order_items
                WHERE status IN ('pending','cooking','ready')""")[0]
    open_sessions = all_("SELECT COUNT(*)::int AS n FROM table_sessions WHERE status<>'closed'")[0]["n"]
    ing = all_("SELECT COUNT(*)::int AS n FROM ingredients WHERE is_active AND status<>'available'")[0]["n"]
    sold_out = all_("SELECT COUNT(*)::int AS n FROM menu_items WHERE is_active AND availability='sold_out'")[0]["n"]
    return jsonable({"date": d, **r, "queue": q, "open_sessions": open_sessions,
                     "ingredients_alert": ing, "sold_out_menus": sold_out})
