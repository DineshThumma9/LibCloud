import asyncio
import base64
from collections import defaultdict
import io
import logging
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import time
from typing import Callable, Iterable, Optional

import httpx

from app.client import GitHubAPIError, GraphGithubClient
from app.config import settings
from app.constants import TARGETS, slug_for
from app.deps import get_db
from app.jobs import JobManager
from app.models import PKGInfo, merge_pkg_dicts
from app.parsers import DependencyParser, cargo_workspace_names
from app.queries import REPO_DEP_QUERY, REPOS_QUERY
from app.storage import DepsDB


log = logging.getLogger(__name__)

_SCAN_SEMAPHORE: Optional[asyncio.Semaphore] = None
_SCAN_IGNORE_PARTS = frozenset({"node_modules", ".venv", "venv", ".git", "target"})
_DOCKER_TARGETS = frozenset({"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml"})


def get_scan_semaphore() -> asyncio.Semaphore:
    global _SCAN_SEMAPHORE
    if _SCAN_SEMAPHORE is None:
        _SCAN_SEMAPHORE = asyncio.Semaphore(settings.max_concurrent_repo_scans)
    return _SCAN_SEMAPHORE


def _decode_bytes(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("utf-16")


def _read_file_text(path: Path) -> str:
    return _decode_bytes(path.read_bytes())


def _cargo_exclude_names(contents: Iterable[str]) -> set[str]:
    """Compute local Rust workspace crate names to exclude and log the count."""
    exclude = cargo_workspace_names(list(contents))
    if exclude:
        log.info("  │  rust workspace: excluding %d local crate name(s)", len(exclude))
    return exclude


class GraphGithubAPI:
    def __init__(
        self,
        username: str,
        token: str = None,
        allow_fork: bool = False,
        job_manager: Optional[JobManager] = None,
        report_dir: Optional[Path] = None,
        client: Optional[httpx.AsyncClient] = None,
        cache: Optional[DepsDB] = None,
    ):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        self.allow_fork = allow_fork
        self.username = username
        self.ghc = GraphGithubClient(token=self.token, client=client)
        self.dep_db = cache if cache is not None else get_db()
        self.parser = DependencyParser()
        self.job_manager = job_manager 
        self.report_dir = Path(report_dir) if report_dir is not None else None
        self.repo_count = 0
        

    @property
    def token_exists(self) -> bool:
        return bool(self.token)

    async def aclose(self):
        if hasattr(self, "ghc") and self.ghc:
            await self.ghc.close()

    async def __aenter__(self):
        return self 
    
    async def __aexit__(self, *args):
        await self.aclose()

    def _ingest_manifest_text(self, content: str, origin: str, rel_path: str, pkg_dic: dict[str, PKGInfo], repo: str = "", exclude: Optional[set[str]] = None):
        before = len(pkg_dic)
        sub_dic = self.parser.parser(
            content, origin, repo_owner=self.username, repo_name=repo, exclude=exclude
        )
        merge_pkg_dicts(pkg_dic, sub_dic)
        extracted = len(pkg_dic) - before
        log.info("  │    %-50s → %d package(s)", rel_path, extracted)

    def _ingest_manifest_file(self, file_path: Path, origin: str, pkg_dic: dict[str, PKGInfo], root: Path, repo: str = "", exclude: Optional[set[str]] = None):
        try:
            rel_path = str(file_path.relative_to(root))
            content = _read_file_text(file_path)
            self._ingest_manifest_text(content, rel_path, rel_path, pkg_dic, repo=repo, exclude=exclude)
        except Exception as e:
            log.warning("  │    failed to parse %s: %s", file_path, e)

    async def _fetch_tarball_bytes(self, repo: str) -> Optional[bytes]:
        archive_url = f"https://github.com/{self.username}/{repo}/archive/HEAD.tar.gz"
        try:
            res = await self.ghc.client.get(archive_url, follow_redirects=True, timeout=25.0)
            if res.status_code == 200:
                return res.content
            if res.status_code in (401, 403, 404) and self.token:
                api_url = f"https://api.github.com/repos/{self.username}/{repo}/tarball"
                headers = {"Authorization": f"Bearer {self.token}"}
                res = await self.ghc.client.get(api_url, headers=headers, follow_redirects=True, timeout=25.0)
                if res.status_code == 200:
                    return res.content
        except Exception as e:
            log.warning("  │  tarball fetch failed for %s/%s: %s", self.username, repo, e)
        return None

    def _scan_manifest_entries(
        self,
        entries: Iterable[tuple[str, Callable[[], Optional[bytes]]]],
        pkg_dic: dict[str, PKGInfo],
        repo: str = "",
    ) -> None:
        """Walk (rel_path, read_bytes) pairs and ingest supported manifests and workflows."""
        target_set = set(TARGETS)
        found_by_target: dict[str, list[tuple[str, Callable[[], Optional[bytes]]]]] = defaultdict(list)
        wf_entries: list[tuple[str, Callable[[], Optional[bytes]]]] = []

        for rel_path, read_bytes in entries:
            parts = Path(rel_path).parts
            if not parts or any(p in _SCAN_IGNORE_PARTS for p in parts[:-1]):
                continue
            fname = parts[-1]
            if fname in target_set:
                found_by_target[fname].append((rel_path, read_bytes))
            if parts[:-1] == (".github", "workflows") and fname.endswith((".yml", ".yaml")):
                wf_entries.append((rel_path, read_bytes))

        cargo_contents = []
        for _, read_bytes in found_by_target.get("Cargo.toml") or ():
            try:
                raw = read_bytes()
                if raw is not None:
                    cargo_contents.append(_decode_bytes(raw))
            except Exception:
                pass
        cargo_exclude = _cargo_exclude_names(cargo_contents)

        for target in TARGETS:
            matches = found_by_target.get(target)
            if not matches:
                continue
            if target.lower() in _DOCKER_TARGETS:
                pkg = pkg_dic["Docker"]
                pkg.count += 1
                pkg.dep_origin = "docker"
                pkg.raw_names.add("docker")
                log.info("  │  ✓ Docker detected from %s in %s", target, repo)
                continue
            matches.sort(key=lambda item: item[0])
            log.info("  │  found %d × %s", len(matches), target)
            for rel_path, read_bytes in matches:
                try:
                    raw = read_bytes()
                    if raw is None:
                        continue
                    self._ingest_manifest_text(
                        _decode_bytes(raw), rel_path, rel_path, pkg_dic, repo=repo,
                        exclude=cargo_exclude if target == "Cargo.toml" else None,
                    )
                except Exception as e:
                    log.warning("  │    failed to parse %s: %s", rel_path, e)

        if wf_entries:
            wf_entries.sort(key=lambda item: item[0])
            log.info("  │  found %d × workflow file(s)", len(wf_entries))
            for rel_path, read_bytes in wf_entries:
                try:
                    raw = read_bytes()
                    if raw is None:
                        continue
                    self._ingest_manifest_text(_decode_bytes(raw), rel_path, rel_path, pkg_dic, repo=repo)
                except Exception as e:
                    log.warning("  │    failed to parse %s: %s", rel_path, e)

    def _scan_tarball_bytes(self, raw_bytes: bytes, pkg_dic: dict[str, PKGInfo], repo: str = "") -> None:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as tf:
            def _read_member(member: tarfile.TarInfo) -> Optional[bytes]:
                extracted = tf.extractfile(member)
                return extracted.read() if extracted is not None else None

            entries = [
                (member.name.split("/", 1)[1], lambda m=member: _read_member(m))
                for member in tf.getmembers()
                if member.isfile() and "/" in member.name
            ]
            self._scan_manifest_entries(entries, pkg_dic, repo=repo)

    async def _emit_packages(self, repo: str, packages: dict[str, PKGInfo]):
        if not packages or not self.job_manager:
            return
        package_list = [
            {
                "slug": slug_for(norm),
                "name": norm,
                "count": pkg.count,
                "dep_origin": pkg.dep_origin,
            }
            for norm, pkg in packages.items()
        ]
        await self.job_manager.emit("package.found", {
            "repo": repo,
            "packages": package_list,
        })




    async def fetch_all_user_repos(self) -> list[dict]:


        
        all_repos = []
        cursor = None
        has_next = True
        page = 0
        log.info("Fetching repos for user: %s (forks=%s, private=%s)", self.username, self.allow_fork, self.token_exists)
        total_so_far = 0 
        total_count = 0
        while has_next:
            page += 1
            payload = {
                "query": REPOS_QUERY,
                "variables": {"owner": self.username, "cursor": cursor},
            }
            user_data = await self.ghc.execute(variables=payload)
            if not isinstance(user_data, dict):
                log.warning("Unexpected GitHub API response on page %d — stopping", page)
                if page == 1:
                    raise GitHubAPIError("GitHub API returned an empty response.")
                break

            user_obj = user_data.get("user")
            if user_obj is None:
                if page == 1:
                    raise ValueError(f"User '{self.username}' does not exist.")
                break

            repos_container = user_obj.get("repositories") or {}
            if page == 1:
                total_count = repos_container.get("totalCount", 0)
                if self.job_manager:
                    await self.job_manager.emit("repo.discovered", {
                        "username": self.username,
                        "total_repos": total_count,
                    })

            nodes = repos_container.get("nodes") or []

            for repo in nodes:
                name = repo.get("name", "?")

                if not self.allow_fork and repo.get("isFork"):
                    log.debug("  skip %-40s (fork)", name)
                    continue
                if repo.get("isPrivate") and not self.token_exists:
                    log.debug("  skip %-40s (private, no token)", name)
                    continue
                if not repo.get("defaultBranchRef"):
                    log.debug("  skip %-40s (empty)", name)
                    continue
                log.debug("  + %-40s", name)
                all_repos.append(repo)

            page_info = repos_container.get("pageInfo") or {}
            has_next = page_info.get("hasNextPage", False)
            cursor = page_info.get("endCursor")
            total_so_far += len(nodes)
            total_repos = total_count if total_count > 0 else total_so_far
            if self.job_manager:
                await self.job_manager.emit("repo.page", {
                    "page": page,
                    "count": len(nodes),
                    "total_so_far": total_so_far,
                    "total_repos": total_repos
                })

        log.info("Found %d repos for %s", len(all_repos), self.username)
        self.repo_count = len(all_repos)
        if self.job_manager:
            await self.job_manager.emit("repo.listed",{
                "total":len(all_repos)
            })
        return all_repos



    def _normalize_cached(
        self, norm_key: str, dep_origin: str, raw_names: set[str], repo_name: str = ""
    ) -> tuple[Optional[str], Optional[str]]:
        """Re-apply current rules to a cached package group.

        A cached key may be stale or may have been cleaned with the old rules,
        which stripped npm scopes. When the key no longer maps as-is, a single
        raw name is enough to recover the current identity.
        """
        norm, lang = self.parser.normalize_pkg(
            norm_key, dep_origin, repo_owner=self.username, repo_name=repo_name
        )
        if norm and norm != norm_key:
            return norm, lang
        if not raw_names:
            return norm, lang

        resolved: dict[str, Optional[str]] = {}
        for raw in sorted(raw_names):
            candidate, candidate_lang = self.parser.normalize_pkg(
                raw, dep_origin, repo_owner=self.username, repo_name=repo_name
            )
            if candidate and candidate != norm_key:
                resolved[candidate] = candidate_lang
        if len(resolved) == 1:
            candidate, candidate_lang = next(iter(resolved.items()))
            return candidate, candidate_lang
        return norm, lang

    async def fetch_repo_deps(self, repo: str, repo_sha: str = "", index: int = 0, total: int = 0):
        start = time.time()
        pkg_dic: dict[str, PKGInfo] = defaultdict(PKGInfo)
        announced_slugs: set[str] = set()
        cache_hit = False

        if self.job_manager:
            await self.job_manager.emit("repo.scan.start", {
                "username": self.username,
                "repo": repo,
                "index": index,
                "total": total,
            })

        try:
            res = await self.dep_db.get_repo_deps(username=self.username, repo=repo, repo_sha=repo_sha)
            if res is not None:
                for norm_key, data in res.items():
                    if isinstance(data, dict):
                        dep_origin = data.get("dep_origin", "")
                        count = data.get("count", 0)
                        raw_names = set(data.get("raw_names", []))
                        # Re-normalize using current rules so normalization/noise updates take effect even on cache hits
                        norm, lang = self._normalize_cached(norm_key, dep_origin, raw_names, repo_name=repo)
                        if norm:
                            pkg = pkg_dic[norm]
                            pkg.count += count
                            pkg.dep_origin = lang or dep_origin
                            pkg.raw_names.update(raw_names)
                            pkg.manifest = data.get("manifest", "") or pkg.manifest
                            pkg.origin_paths.update(data.get("origin_paths", []))
                    else:
                        norm, _ = self.parser.normalize_pkg(norm_key, "", repo_owner=self.username, repo_name=repo)
                        if norm:
                            pkg_dic[norm] = data
                log.info("  ⚡ [Cache HIT: Repo] %s/%s (%d packages restored — scan skipped)", self.username, repo, len(pkg_dic))
                cache_hit = True
                return pkg_dic

            log.info("  ┌─ %s/%s", self.username, repo)

            variables = {"owner": self.username, "repo": repo}
            dep_json = {"query": REPO_DEP_QUERY, "variables": variables}
            try:
                result = await self.ghc.execute(dep_json)
            except GitHubAPIError as e:
                log.warning("  │  GraphQL dependency lookup failed for %s/%s (%s) — falling back", self.username, repo, e)
                result = None

            repo_data = (result or {}).get("repository") or {}
            has_docker = bool(
                repo_data.get("dockerfile")
                or repo_data.get("dockerfile_lower")
                or repo_data.get("docker_compose")
                or repo_data.get("docker_compose_yaml")
                or repo_data.get("compose_yaml")
            )
            if has_docker:
                pkg = pkg_dic["Docker"]
                pkg.count += 1
                pkg.dep_origin = "docker"
                pkg.raw_names.add("docker")
                log.info("  │  ✓ Docker detected in %s", repo)

            manifests = (repo_data.get("dependencyGraphManifests") or {}).get("nodes") or []

            if manifests:
                log.info("  │  path: GitHub dependency graph API (%d manifest(s))", len(manifests))
                for manifest in manifests:
                    raw_fname = manifest["filename"]
                    fname = Path(raw_fname).name

                    if fname in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "poetry.lock", "Pipfile.lock", "uv.lock", "Cargo.lock"):
                        continue

                    before = len(pkg_dic)
                    manifest_pkgs: dict[str, PKGInfo] = {}
                    for dep in (manifest.get("dependencies") or {}).get("nodes") or []:
                        raw_dep = dep.get("packageName") if isinstance(dep, dict) else None
                        if not raw_dep:
                            continue

                        norm_dep, lang = self.parser.normalize_pkg(
                            raw_dep, raw_fname, repo_owner=self.username, repo_name=repo
                        )
                        if norm_dep and lang:
                            pkg = pkg_dic[norm_dep]
                            pkg.count += 1
                            pkg.dep_origin = lang
                            pkg.manifest = fname
                            pkg.origin_paths.add(raw_fname)
                            pkg.raw_names.add(raw_dep)

                            delta = manifest_pkgs.get(norm_dep)
                            if delta is None:
                                manifest_pkgs[norm_dep] = PKGInfo(
                                    count=1,
                                    dep_origin=lang,
                                    raw_names={raw_dep},
                                    manifest=fname,
                                    origin_paths={raw_fname},
                                )
                            else:
                                delta.count += 1
                                delta.dep_origin = lang
                                delta.raw_names.add(raw_dep)
                                delta.origin_paths.add(raw_fname)

                    if manifest_pkgs and self.job_manager:
                        await self._emit_packages(repo, manifest_pkgs)
                        announced_slugs.update(manifest_pkgs)

                    extracted = len(pkg_dic) - before
                    log.info("  │  %-30s → %d package(s) extracted", fname, extracted)
                if pkg_dic:
                    log.info("  └─ total: %d unique packages", len(pkg_dic))
                    await self.dep_db.save_repo_deps(
                        username=self.username, repo=repo, repo_sha=repo_sha, pkg_dic=pkg_dic
                    )
                    return pkg_dic

            log.info("  │  path: tarball fallback (no dependency graph)")
            tar_bytes = await self._fetch_tarball_bytes(repo)
            if tar_bytes is not None:
                try:
                    self._scan_tarball_bytes(tar_bytes, pkg_dic, repo=repo)
                    await self.dep_db.save_repo_deps(username=self.username, repo=repo, repo_sha=repo_sha, pkg_dic=pkg_dic)
                    log.info("  └─ total: %d unique packages", len(pkg_dic))
                    return pkg_dic
                except Exception as e:
                    log.warning("  │  tarball parse failed for %s/%s: %s — falling back to git clone", self.username, repo, e)
                    pkg_dic.clear()

            if not shutil.which("git"):
                log.warning("  │  tarball unavailable and git is not installed for %s/%s — skipping", self.username, repo)
                return pkg_dic

            log.info("  │  path: git-clone fallback (tarball unavailable)")
            clone_url = f"https://github.com/{self.username}/{repo}.git"

            with tempfile.TemporaryDirectory() as tmp_dir:
                try:
                    log.info("  │  cloning %s/%s ...", self.username, repo)
                    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
                    if self.token:
                        creds = base64.b64encode(
                            f"x-access-token:{self.token}".encode("utf-8")
                        ).decode("ascii")
                        env["GIT_CONFIG_COUNT"] = "1"
                        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
                        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {creds}"
                    proc = await asyncio.create_subprocess_exec(
                        "git", "clone", "--depth", "1", clone_url, tmp_dir,
                        stdin=asyncio.subprocess.DEVNULL,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                        env=env,
                    )
                    try:
                        await asyncio.wait_for(proc.communicate(), timeout=25.0)
                    except asyncio.TimeoutError:
                        proc.kill()
                        await proc.wait()
                        log.warning("  │  git clone timed out for %s/%s — skipping clone", self.username, repo)
                        return pkg_dic
                    if getattr(proc, "returncode", 0) not in (0, None):
                        log.warning("  │  git clone failed for %s/%s (exit %s) — skipping cache", self.username, repo, proc.returncode)
                        return pkg_dic
                    log.info("  │  clone done, scanning for: %s", TARGETS)

                    root = Path(tmp_dir)
                    entries: list[tuple[str, Callable[[], Optional[bytes]]]] = []
                    for dirpath, dirnames, filenames in os.walk(root):
                        dirnames[:] = sorted(d for d in dirnames if d not in _SCAN_IGNORE_PARTS)
                        for fname in sorted(filenames):
                            fpath = Path(dirpath) / fname
                            rel_path = fpath.relative_to(root).as_posix()
                            entries.append((rel_path, fpath.read_bytes))
                    self._scan_manifest_entries(entries, pkg_dic, repo=repo)

                except Exception as e:
                    log.error("  │  clone failed for %s/%s: %s", self.username, repo, e)
                    return pkg_dic

            await self.dep_db.save_repo_deps(username=self.username, repo=repo, repo_sha=repo_sha, pkg_dic=pkg_dic)
            log.info("  └─ total: %d unique packages", len(pkg_dic))
            return pkg_dic
        finally:
            remaining = (
                {norm: pkg for norm, pkg in pkg_dic.items() if norm not in announced_slugs}
                if announced_slugs
                else pkg_dic
            )
            await self._emit_packages(repo, remaining)
            if self.job_manager:
                await self.job_manager.emit("repo.scan.done", {
                    "repo": repo,
                    "index": index,
                    "cache_hit": cache_hit,
                    "ms": int((time.time() - start) * 1000),
                    "package_count": len(pkg_dic),
                })

    async def fetch_all_repos_deps(self, export_csv: bool = True):
        # Fetches every repo of users 
        repos = await self.fetch_all_user_repos()

        log.info("=" * 60)
        log.info("Scanning dependencies across %d repos for %s", len(repos), self.username)
        log.info("=" * 60)

        # Complete counter of Lib used in All Repo 
        pkg_dics = defaultdict(PKGInfo)
        semp = get_scan_semaphore()

        async def task(i: int, repo: dict):
            async with semp:
                log.info("[%d/%d] %s", i, len(repos), repo["name"])
                # Fetches a Single repo deps 
                defaultRef = repo.get("defaultBranchRef")
                if not defaultRef:
                    return None 
                target_sha = (defaultRef.get("target") or {}).get("oid", "")
                return await self.fetch_repo_deps(repo=repo["name"], repo_sha=target_sha, index=i, total=len(repos))

        results = await asyncio.gather(*(task(i, repo) for i, repo in enumerate(repos, 1)))

        # Aggregate everything and Return 
        for r in results:
            if r:
                merge_pkg_dicts(pkg_dics, r)

        top_10 = sorted(pkg_dics.items(), key=lambda x: x[1].count, reverse=True)[:10]
        log.info("=" * 60)
        log.info("Done. %d unique packages found across all repos", len(pkg_dics))
        log.info("Top 10: %s", [(k, v.count) for k, v in top_10])
        log.info("=" * 60)

        if export_csv:
            if self.report_dir:
                if self.parser.can_records:
                    self.parser.export_filtered_csv(self.report_dir / "filtered.csv")
                if self.parser.unnormalized_records:
                    self.parser.export_unnormalized_csv(self.report_dir / "unnormalized.csv")

        return pkg_dics


