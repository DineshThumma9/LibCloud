"""Catalog store for querying unified tech_catalog collection in MongoDB."""

import logging
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.storage.base import BaseStore

log = logging.getLogger(__name__)


class CatalogStore(BaseStore):
    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.collection = db["tech_catalog"]
        # In-memory fast cache for alias hits
        self._mem_alias_cache: dict[str, Optional[dict]] = {}

    async def find_by_alias(self, alias: str) -> Optional[dict[str, Any]]:
        """Look up canonical tech entity by any alias (e.g. 'arm64', 'pgx', 'react')."""
        if not alias:
            return None
        key = alias.strip().lower().replace("_", "-")
        if key in self._mem_alias_cache:
            return self._mem_alias_cache[key]

        try:
            # Check multikey index on aliases array
            doc = await self.collection.find_one({"aliases": key})
            if not doc and "-" in key:
                # Also try compact format (e.g. "socket-io" -> "socketio")
                compact = key.replace("-", "")
                doc = await self.collection.find_one({"aliases": compact})
            if not doc and "." in key:
                # E.g. "vue.js" -> "vuejs" or "socket.io" -> "socketdotio"
                doc = await self.collection.find_one({"aliases": key.replace(".", "")})
                if not doc:
                    doc = await self.collection.find_one({"aliases": key.replace(".", "dot")})
            if not doc and "dot" in key:
                # E.g. "socketdotio" -> "socket.io" or "socketio"
                doc = await self.collection.find_one({"aliases": key.replace("dot", ".")})
                if not doc:
                    doc = await self.collection.find_one({"aliases": key.replace("dot", "")})

            self._mem_alias_cache[key] = doc
            return doc
        except Exception as e:
            self._warn_db(e)
            return None

    async def search_text(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Full-text search across canonical names, aliases, and tags."""
        if not query:
            return []
        try:
            cursor = self.collection.find(
                {"$text": {"$search": query}},
                {"score": {"$meta": "textScore"}},
            ).sort([("score", {"$meta": "textScore"})]).limit(limit)
            return await cursor.to_list(length=limit)
        except Exception as e:
            self._warn_db(e)
            return []

    async def add_alias(self, canonical_id: str, new_alias: str) -> bool:
        """Add a new alias to an existing canonical tech entity."""
        clean_alias = new_alias.strip().lower()
        try:
            res = await self.collection.update_one(
                {"_id": canonical_id.strip().lower()},
                {"$addToSet": {"aliases": clean_alias}},
            )
            # Invalidate memory cache for this alias
            self._mem_alias_cache.pop(clean_alias, None)
            return res.modified_count > 0
        except Exception as e:
            self._warn_db(e)
            return False

    def clear_mem_cache(self):
        self._mem_alias_cache.clear()
