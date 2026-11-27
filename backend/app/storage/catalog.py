"""Catalog store for querying unified tech_catalog collection in MongoDB."""

import logging
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.storage.base import BaseStore

log = logging.getLogger(__name__)


class CatalogStore(BaseStore):
    MAX_MEM_ALIASES = 2000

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
            return self._lru_set(
                self._mem_alias_cache, key, self._mem_alias_cache[key], self.MAX_MEM_ALIASES
            )
        if not self._db_available:
            return None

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

            self._mark_db_ok()
            self._lru_set(self._mem_alias_cache, key, doc, self.MAX_MEM_ALIASES)
            return doc
        except Exception as e:
            self._warn_db(e)
            return None
