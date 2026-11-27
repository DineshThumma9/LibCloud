import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.storage.base import BaseStore

log = logging.getLogger(__name__)


class IconStore(BaseStore):
    MAX_MEM_ICONS = 2000

    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.collection = db["icons"]
        self._mem_icons: dict[str, str] = {}
        self._mem_urls: dict[str, str] = {}

    def _remember(self, key: str, icon_uri: str, source_url: str) -> None:
        self._lru_set(self._mem_icons, key, icon_uri, self.MAX_MEM_ICONS)
        self._mem_urls.pop(key, None)
        self._mem_urls[key] = source_url
        while len(self._mem_urls) > self.MAX_MEM_ICONS:
            self._mem_urls.pop(next(iter(self._mem_urls)), None)

    async def save_icon(self, slug: str, icon_uri: str, source_url: str = ""):
        key = slug.strip().lower()
        self._remember(key, icon_uri, source_url)
        if not self._db_available:
            return
        try:
            await self.collection.update_one(
                {"_id": key},
                {"$set": {"icon_uri": icon_uri, "source_url": source_url}},
                upsert=True,
            )
            self._mark_db_ok()
            log.info("💾 [Cache SAVED: MongoDB] Icon for %r", key)
        except Exception as e:
            self._warn_db(e)

    async def get_icon(self, slug: str) -> Optional[str]:
        entry = await self.get_icon_entry(slug)
        return entry[0] if entry else None

    async def get_icon_entry(self, slug: str) -> Optional[tuple[str, str]]:
        key = slug.strip().lower()
        if key in self._mem_icons:
            icon_uri = self._mem_icons[key]
            source_url = self._mem_urls.get(key, "")
            self._remember(key, icon_uri, source_url)
            log.info("⚡ [Cache HIT: Memory] Icon for %r", key)
            return icon_uri, source_url
        if not self._db_available:
            return None
        try:
            doc = await self.collection.find_one({"_id": key})
            self._mark_db_ok()
            if doc:
                icon_uri = doc.get("icon_uri")
                source_url = doc.get("source_url", "")
                if icon_uri:
                    self._remember(key, icon_uri, source_url)
                    log.info("⚡ [Cache HIT: MongoDB] Icon for %r", key)
                    return icon_uri, source_url
        except Exception as e:
            self._warn_db(e)
        return None

    async def delete_icon(self, slug: str):
        key = slug.strip().lower()
        self._mem_icons.pop(key, None)
        self._mem_urls.pop(key, None)
        if not self._db_available:
            return
        try:
            await self.collection.delete_one({"_id": key})
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)

    async def clear(self):
        self._mem_icons.clear()
        self._mem_urls.clear()
        if not self._db_available:
            return
        try:
            await self.collection.drop()
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
