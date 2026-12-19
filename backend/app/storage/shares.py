import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.storage.base import BaseStore

log = logging.getLogger(__name__)


class ShareStore(BaseStore):
    """Stores immutable share scenes.

    A share is a layout snapshot produced by the browser. Rendered SVG/PNG
    renditions are derived on demand and cached separately; Mongo only holds
    the scene, so documents stay small and writes stay fast.
    """

    MAX_MEM_SHARES = 500

    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.collection = db["shares"]
        self._mem_shares: dict[str, dict] = {}
        self._indexes_ready = False

    async def ensure_indexes(self):
        if self._indexes_ready or not self._db_available:
            return
        try:
            await self.collection.create_index("share_id", unique=True)
            self._mark_db_ok()
            self._indexes_ready = True
        except Exception as e:
            self._warn_db(e)

    def _remember(self, share_id: str, doc: dict) -> dict:
        """Store a share in the bounded in-memory LRU cache."""
        return self._lru_set(self._mem_shares, share_id, doc, self.MAX_MEM_SHARES)

    async def upsert_share(self, doc: dict) -> str:
        share_id = doc["share_id"]
        self._remember(share_id, doc)
        if not self._db_available:
            return share_id
        await self.ensure_indexes()
        try:
            await self.collection.update_one(
                {"share_id": share_id},
                {"$set": doc},
                upsert=True,
            )
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
        return share_id

    async def get_share(self, share_id: str) -> Optional[dict]:
        if share_id in self._mem_shares:
            return self._remember(share_id, self._mem_shares[share_id])
        if not self._db_available:
            return None
        await self.ensure_indexes()
        try:
            doc = await self.collection.find_one({"share_id": share_id})
            self._mark_db_ok()
            if doc:
                doc.pop("_id", None)
                self._remember(share_id, doc)
                return doc
        except Exception as e:
            self._warn_db(e)
        return None

    async def delete_share(self, share_id: str) -> None:
        self._mem_shares.pop(share_id, None)
        if not self._db_available:
            return
        try:
            await self.collection.delete_one({"share_id": share_id})
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)

    async def clear(self) -> None:
        self._mem_shares.clear()
        if not self._db_available:
            return
        try:
            await self.collection.drop()
            self._indexes_ready = False
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
