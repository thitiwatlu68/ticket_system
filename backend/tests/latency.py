"""วัดความเร็วเรียลไทม์: จำลองลูกค้า 13 โต๊ะสั่งอาหารพร้อมกัน แล้ววัดเวลาที่ "จอครัวเห็นออเดอร์"
(ตัวชี้วัดข้อ 4.3: ภายใน 1-3 วินาที แม้เปิดใช้งานพร้อมกันทั้ง 13 โต๊ะ)

รัน:  docker compose exec backend python tests/latency.py            (ค่าเริ่มต้น 13 โต๊ะ 3 รอบ)
      docker compose exec backend python tests/latency.py 13 5
ใช้ข้อมูลจริงในฐานข้อมูล: จะสร้างแล้วปิดบิลของวันนี้ ก่อนเดโมให้กดรีเซ็ตข้อมูลเดโม"""
import asyncio
import json
import os
import statistics
import sys
import time

import httpx
import websockets

BASE = os.environ.get("BASE_URL", "http://localhost:8000")
WS = BASE.replace("http", "ws", 1)
A = BASE + "/api/v1"


async def main(n_tables=13, rounds=3):
    async with httpx.AsyncClient(base_url=A, timeout=15) as c:
        tok = lambda r: {"Authorization": "Bearer " + r.json()["access_token"]}
        front = tok(await c.post("/auth/login", json={"username": "front1", "password": "demo1234"}))
        kit = await c.post("/auth/login", json={"username": "kitchen1", "password": "demo1234"})
        ktoken = kit.json()["access_token"]; kitchen = tok(kit)
        menu = (await c.get("/menu")).json()
        water = next(i for cat in menu["categories"] for i in cat["items"] if i["name"] == "น้ำเปล่า")
        opt = [water["option_groups"][0]["options"][0]["id"]] if water["option_groups"] else []
        tables = [t for t in (await c.get("/tables", headers=front)).json() if not t["session_id"]][:n_tables]
        sessions = []
        for t in tables:
            s = (await c.post("/tables/%d/sessions" % t["id"], headers=front)).json()
            link = (await c.get("/sessions/%d/link" % s["id"], headers=front)).json()["url"].split("t=")[1]
            sessions.append((s["id"], {"X-Session-Token": link}))
        print("เปิดโต๊ะ %d โต๊ะ  ส่งออเดอร์พร้อมกัน %d รอบ" % (len(sessions), rounds))
        lat, sent_at, item_ids = [], {}, []

        async with websockets.connect("%s/ws?channel=kitchen&token=%s" % (WS, ktoken)) as ws:
            async def order(sid, ct):
                t0 = time.perf_counter()
                r = await c.post("/orders", headers=ct, json={"items": [{"menu_item_id": water["id"], "quantity": 1, "option_ids": opt}]})
                r.raise_for_status()
                oid = r.json()["order_id"]
                sent_at[oid] = t0
                item_ids.extend(i["order_item_id"] for i in r.json()["items"])

            for _ in range(rounds):
                sent_at.clear()
                await asyncio.gather(*(order(s, ct) for s, ct in sessions))
                got = 0
                while got < len(sessions):
                    ev = json.loads(await asyncio.wait_for(ws.recv(), 5))
                    if ev["event"] == "order.created" and ev["data"]["order_id"] in sent_at:
                        lat.append(time.perf_counter() - sent_at[ev["data"]["order_id"]]); got += 1
                await asyncio.sleep(0.3)

        for iid in item_ids:  # เก็บกวาด: ทำให้เสร็จทั้งหมดแล้วปิดบิล
            await c.post("/order-items/%d/claim" % iid, headers=kitchen)
            await c.patch("/order-items/%d/status" % iid, headers=kitchen, json={"status": "ready"})
        for sid, _ in sessions:
            await c.post("/sessions/%d/pay" % sid, headers=front, json={"method": "cash"})

    lat.sort()
    p95 = lat[int(len(lat) * 0.95) - 1]
    print("\nผลวัด %d ออเดอร์ (ครัวเห็นออเดอร์หลังกดสั่ง)" % len(lat))
    print("  เฉลี่ย %.0f ms | มัธยฐาน %.0f ms | P95 %.0f ms | สูงสุด %.0f ms" % (
        statistics.mean(lat) * 1000, statistics.median(lat) * 1000, p95 * 1000, lat[-1] * 1000))
    ok = lat[-1] < 3
    print("  เกณฑ์ 1-3 วินาที: %s" % ("ผ่าน" if ok else "ไม่ผ่าน"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 13, int(sys.argv[2]) if len(sys.argv) > 2 else 3))
