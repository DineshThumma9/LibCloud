import logging

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.storage.base import BaseStore

log = logging.getLogger(__name__)


class RepoStore(BaseStore):
    MAX_MEM_REPOS = 1000
    # Old grouped counts cannot be split reliably after an alias changes.
    NORMALIZATION_VERSION = 2

    def __init__(self, db: AsyncIOMotorDatabase):
        super().__init__(db)
        self.collection = db["repos"]
        self._mem_repos: dict[str, dict] = {}
        self._indexes_ready = False

    async def ensure_indexes(self):
        if self._indexes_ready or not self._db_available:
            return
        try:
            await self.collection.create_index("user_repo", unique=True)
            self._mark_db_ok()
            self._indexes_ready = True
        except Exception as e:
            self._warn_db(e)

    async def get_repo_deps(self, username: str, repo: str, repo_sha: str):
        user_repo_key = f"{username}/{repo}"
        mem = self._mem_repos.get(user_repo_key)
        if (
            mem and mem.get("repo_sha") == repo_sha
            and mem.get("normalization_version") == self.NORMALIZATION_VERSION
        ):
            self._lru_set(self._mem_repos, user_repo_key, mem, self.MAX_MEM_REPOS)
            pkg_data = mem.get("pkg_dic")
            pkg_count = len(pkg_data) if isinstance(pkg_data, dict) else 0
            log.info("⚡ [Cache HIT: Memory] Repo %s (sha: %s, %d packages)", user_repo_key, repo_sha[:8] if repo_sha else "none", pkg_count)
            return pkg_data

        if not self._db_available:
            return None

        await self.ensure_indexes()
        try:
            doc = await self.collection.find_one({"user_repo": user_repo_key})
            self._mark_db_ok()
            if (
                doc and doc.get("repo_sha") == repo_sha
                and doc.get("normalization_version") == self.NORMALIZATION_VERSION
            ):
                pkg_data = doc.get("pkg_dic")
                self._lru_set(self._mem_repos, user_repo_key, doc, self.MAX_MEM_REPOS)
                pkg_count = len(pkg_data) if isinstance(pkg_data, dict) else 0
                log.info("⚡ [Cache HIT: MongoDB] Repo %s (sha: %s, %d packages)", user_repo_key, repo_sha[:8] if repo_sha else "none", pkg_count)
                return pkg_data
        except Exception as e:
            self._warn_db(e)
        return None

    async def save_repo_deps(self, username: str, repo: str, repo_sha: str, pkg_dic: dict):
        user_repo_key = f"{username}/{repo}"
        serializable_pkg_dic = {
            k: {
                "count": v.count,
                "dep_origin": v.dep_origin,
                "raw_names": list(v.raw_names),
                "manifest": v.manifest,
                "origin_paths": list(v.origin_paths),
            }
            for k, v in pkg_dic.items()
        }
        record = {
            "pkg_dic": serializable_pkg_dic,
            "repo_sha": repo_sha,
            "normalization_version": self.NORMALIZATION_VERSION,
        }
        self._lru_set(
            self._mem_repos,
            user_repo_key,
            record,
            self.MAX_MEM_REPOS,
        )
        if not self._db_available:
            return pkg_dic
        await self.ensure_indexes()
        try:
            await self.collection.update_one(
                {"user_repo": user_repo_key},
                {"$set": record},
                upsert=True,
            )
            self._mark_db_ok()
            log.info("💾 [Cache SAVED: MongoDB] Repo %s (%d packages, sha: %s)", user_repo_key, len(pkg_dic), repo_sha[:8] if repo_sha else "none")
        except Exception as e:
            self._warn_db(e)
        return pkg_dic

    async def clear(self):
        self._mem_repos.clear()
        if not self._db_available:
            return
        try:
            await self.collection.drop()
            self._indexes_ready = False
            self._mark_db_ok()
        except Exception as e:
            self._warn_db(e)
