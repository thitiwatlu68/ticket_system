"""WebSocket Hub: ส่งเหตุการณ์ให้หน้าจอที่เปิดอยู่ ช่อง kitchen / front / session:<id>
emit() เรียกได้จากทุก thread (endpoint ที่เป็น def ธรรมดารันใน threadpool)"""
import asyncio
import datetime
from collections import defaultdict


class Hub:
    def __init__(self):
        self.channels = defaultdict(set)
        self.loop = None

    def bind(self, loop):
        self.loop = loop

    async def connect(self, channel, ws):
        await ws.accept()
        self.channels[channel].add(ws)

    def disconnect(self, channel, ws):
        self.channels[channel].discard(ws)

    async def _publish(self, event, data, channels):
        msg = {"event": event, "data": {**data, "at": datetime.datetime.now(
            datetime.timezone.utc).isoformat()}}
        for ch in channels:
            for ws in list(self.channels.get(ch, ())):
                try:
                    await ws.send_json(msg)
                except Exception:
                    self.disconnect(ch, ws)

    def emit(self, event, data, channels):
        """ส่งเหตุการณ์ (ไม่รอผล); channels เป็นรายการชื่อช่อง หรือ ['*'] = ทุกช่อง"""
        if self.loop is None:
            return
        if "*" in channels:
            channels = list(self.channels.keys())
        asyncio.run_coroutine_threadsafe(self._publish(event, data, channels), self.loop)

    def session_channels(self, session_id):
        return ["kitchen", "front", "session:%d" % session_id]


hub = Hub()
