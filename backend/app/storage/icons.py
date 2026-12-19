from datetime import datetime, timedelta, timezone
import logging
import re
import time
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config import settings
from app.storage.base import BaseStore

log = logging.getLogger(__name__)

_CACHEABLE_MISS_REASONS = frozenset({"provider_missing", "no_logo_expected"})


class IconStore(BaseStore):
    MAX_MEM_ICONS = 2000

    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.collection = db["icons"]
        self.miss_collection = db["icon_misses"]
        self._mem_icons: dict[str, str] = {}
        self._mem_urls: dict[str, str] = {}
        self._mem_misses: dict[str, tuple[str, int, float]] = {}
        self._miss_index_ready = False

    def _remember(self, key: str, icon_uri: str, source_url: str) -> None:
        self._lru_set(self._mem_icons, key, icon_uri, self.MAX_MEM_ICONS)
        self._lru_set(self._mem_urls, key, source_url, self.MAX_MEM_ICONS)

    async def _ensure_miss_ttl_index(self) -> None:
        if self._miss_index_ready or not self._db_available:
            return
        try:
            await self.miss_collection.create_index("expires_at", expireAfterSeconds=0)
            self._miss_index_ready = True
        except Exception as e:
            self._warn_db(e)

    async def save_icon(self, slug: str, icon_uri: str, source_url: str = ""):
        key = slug.strip().lower()
        self._remember(key, icon_uri, source_url)
        await self.delete_miss(key)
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
        # Hot icons (React, Docker, Python, ...) should resolve from the local
        # LRU without an Atlas round-trip on every scan.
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
            self._mem_icons.pop(key, None)
            self._mem_urls.pop(key, None)
            return None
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

    async def save_miss(
        self,
        slug: str,
        reason: str,
        ttl_seconds: Optional[int] = None,
        version: Optional[int] = None,
    ) -> None:
        if reason not in _CACHEABLE_MISS_REASONS:
            return
        key = slug.strip().lower()
        ttl = max(60, int(settings.negative_cache_ttl_seconds if ttl_seconds is None else ttl_seconds))
        ver = int(settings.negative_cache_version if version is None else version)
        expires_epoch = time.time() + ttl
        self._lru_set(self._mem_misses, key, (reason, ver, expires_epoch), self.MAX_MEM_ICONS)
        if not self._db_available:
            return
        await self._ensure_miss_ttl_index()
        try:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
            await self.miss_collection.update_one(
                {"_id": key},
                {"$set": {"reason": reason, "version": ver, "expires_at": expires_at}},
                upsert=True,
            )
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)

    async def get_miss(self, slug: str, version: Optional[int] = None) -> Optional[str]:
        key = slug.strip().lower()
        ver = int(settings.negative_cache_version if version is None else version)
        cached = self._mem_misses.get(key)
        if cached is not None:
            reason, cached_ver, expires_epoch = cached
            if cached_ver == ver and expires_epoch > time.time():
                return reason
            self._mem_misses.pop(key, None)
        if not self._db_available:
            return None
        try:
            doc = await self.miss_collection.find_one({"_id": key})
            self._mark_db_ok()
            if not doc:
                return None
            if doc.get("version") != ver:
                return None
            reason = doc.get("reason")
            expires_at = doc.get("expires_at")
            if isinstance(expires_at, datetime):
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at <= datetime.now(timezone.utc):
                    return None
                expires_epoch = expires_at.timestamp()
            else:
                expires_epoch = time.time() + max(60, int(settings.negative_cache_ttl_seconds))
            if reason in _CACHEABLE_MISS_REASONS:
                self._lru_set(self._mem_misses, key, (reason, ver, expires_epoch), self.MAX_MEM_ICONS)
                return reason
        except Exception as e:
            self._warn_db(e)
        return None

    async def delete_miss(self, slug: str) -> None:
        key = slug.strip().lower()
        suffix = f":{key}"
        # Misses are stored under "dep_origin:slug" as well as the bare slug,
        # so clear both forms when an icon is saved for this slug.
        for mem_key in list(self._mem_misses):
            if mem_key == key or mem_key.endswith(suffix):
                self._mem_misses.pop(mem_key, None)
        if not self._db_available:
            return
        try:
            await self.miss_collection.delete_one({"_id": key})
            delete_many = getattr(self.miss_collection, "delete_many", None)
            if delete_many is not None:
                await delete_many({"_id": {"$regex": f"{re.escape(suffix)}$"}})
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)

    async def clear(self):
        self._mem_icons.clear()
        self._mem_urls.clear()
        self._mem_misses.clear()
        if not self._db_available:
            return
        try:
            await self.collection.drop()
            await self.miss_collection.drop()
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
