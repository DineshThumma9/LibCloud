from __future__ import annotations

import os
import re
from typing import Any, List, Optional
from urllib.parse import urlparse
from pydantic import BaseModel, Field
from app.constants import HOSTING_BLOCKLIST


def extract_host_framework(wrapper_name: str, target_brand: Optional[str] = None) -> Optional[str]:
    """
    Extract the host framework prefix or scope from a wrapper package name.
    Examples:
      "@chat-adapter/slack" -> "chat-adapter"
      "langchain-nomic"     -> "langchain"
      "django-redis"        -> "django"
      "tokio-postgres"      -> "tokio"
      "psycopg2"            -> None
      "boto3"               -> None
    """
    if not wrapper_name:
        return None
    name = wrapper_name.strip().lower()

    # 1. Scoped npm packages (@scope/package)
    if name.startswith("@") and "/" in name:
        scope = name[1:].split("/")[0].strip()
        if scope:
            return scope

    # 2. Delimited packages where target brand is part of the name
    target_tokens = []
    if target_brand:
        target_tokens = [
            t.lower()
            for t in re.split(r"[-_/.:@]+", target_brand.lower())
            if len(t) >= 3
        ]

    for delim in ("-", "_", "/", "."):
        if delim in name:
            parts = [p for p in name.split(delim) if p]
            if len(parts) >= 2:
                # Find which parts are not target tokens
                host_parts = [
                    p for p in parts
                    if len(p) >= 3 and not any(tt == p or tt in p or p in tt for tt in target_tokens)
                ]
                if host_parts and len(host_parts) < len(parts):
                    return delim.join(host_parts)

    return None


def is_wrapper_monorepo(
    github_owner: Optional[str],
    github_repo: Optional[str],
    target_brand: str,
    raw_name: Optional[str] = None,
) -> bool:
    """
    100% Dynamic Monorepo Guard (Zero Hardcoded Orgs).
    An authentic brand repository must contain the target brand name in either
    the GitHub owner or the repository name.
    
    Only flags as collisions when the repository owner or repository name actually
    matches the wrapper's host framework and does not match the target brand.

    Examples:
      target='nomic', raw='langchain-nomic', repo='langchain-ai/langchain' -> True (collision!)
      target='nomic', raw='langchain-nomic', repo='nomic-ai/nomic'         -> False (authentic!)
      target='slack', raw='@chat-adapter/slack', repo='vercel/chat'        -> True (collision!)
      target='@slack/web-api', raw='@chat-adapter/slack', repo='slackapi/node-slack-sdk' -> False (authentic!)
      target='psycopg2', raw='psycopg2', repo='psycopg/psycopg2'           -> False (authentic!)
      target='boto3', raw='boto3', repo='boto/boto3'                       -> False (authentic!)
    """
    if not github_owner or not github_repo or not target_brand:
        return False
    
    target_clean = re.sub(r"[-_.]+", "", target_brand.lower().strip())
    owner_clean = re.sub(r"[-_.]+", "", github_owner.lower().strip())
    repo_clean = re.sub(r"[-_.]+", "", github_repo.lower().strip())

    if len(target_clean) < 3:
        return False

    # 1. Authentic brand repository matches target brand (or any target tokens)
    target_tokens = [
        re.sub(r"[-_.]+", "", t)
        for t in re.split(r"[-_/.:@]+", target_brand.lower())
        if len(t) >= 3
    ]
    all_targets = [target_clean] + target_tokens
    matches_target = any(
        (t in owner_clean or owner_clean in t or t in repo_clean or repo_clean in t)
        for t in all_targets
        if len(t) >= 3
    )
    if matches_target:
        return False

    # 2. If raw_name is provided, check if this is an authentic repo directly matching raw_name
    # (e.g. psycopg/psycopg2 for raw psycopg2, boto/boto3 for raw boto3)
    # BUT only when raw_name is the authentic package itself, not the wrapper's host framework!
    if raw_name:
        host_framework = extract_host_framework(raw_name, target_brand)
        if not host_framework:
            # Standalone package (not a wrapper), so cannot be a wrapper monorepo collision
            return False

        host_clean = re.sub(r"[-_.]+", "", host_framework.lower().strip())
        host_tokens = [
            re.sub(r"[-_.]+", "", t)
            for t in re.split(r"[-_/.:@]+", host_framework.lower())
            if len(t) >= 3
        ]
        all_hosts = [host_clean] + host_tokens

        matches_host = any(
            (h in owner_clean or owner_clean in h or h in repo_clean or repo_clean in h)
            for h in all_hosts
            if len(h) >= 3
        )
        return matches_host

    # Standalone check without raw_name
    return True


class ProjectLinks(BaseModel):
    custom_domain: Optional[str] = None
    github_owner: Optional[str] = None
    github_repo: Optional[str] = None
    target_sdk: Optional[str] = None

    @classmethod
    def parse_urls_to_links(cls, urls: list[str]) -> ProjectLinks:
        custom_domain = None
        github_owner = None
        github_repo = None
        for url in urls:
            if not url or not isinstance(url, str):
                continue

            clean = url.strip()
            # Normalize SSH and git protocols: git@github.com:owner/repo.git or git+ssh://
            clean = re.sub(r"^(?:git\+)?(?:ssh|https?)://git@", "https://", clean)
            clean = re.sub(r"^git@([^:/]+):", r"https://\1/", clean)
            clean = re.sub(r"^git\+?", "", clean).strip()
            if not clean:
                continue

            if not clean.startswith(("http://", "https://")):
                clean = f"https://{clean.lstrip('/')}"

            try:
                parsed = urlparse(clean)
                host = parsed.netloc.lower()
                if ":" in host:
                    host = host.split(":")[0]

                # Check for github repository
                if (host == "github.com" or host.endswith(".github.com")) and not github_owner:
                    path_parts = [p for p in parsed.path.strip("/").split("/") if p]
                    non_repo_routes = {
                        "sponsors", "orgs", "users", "search", "features", "pricing",
                        "marketplace", "about", "topics", "pulls", "issues", "settings"
                    }
                    if path_parts:
                        first = path_parts[0].lower()
                        if first in ("orgs", "users", "sponsors") and len(path_parts) >= 2:
                            github_owner = path_parts[1].replace(".git", "")
                        elif first not in non_repo_routes:
                            github_owner = path_parts[0].replace(".git", "")
                            if len(path_parts) >= 2:
                                github_repo = path_parts[1].replace(".git", "")
                    continue

                clean_host = host[4:] if host.startswith("www.") else host
                is_blocked_host = any(clean_host == b or clean_host.endswith("." + b) for b in HOSTING_BLOCKLIST)
                if clean_host and not is_blocked_host:
                    if custom_domain is None:
                        # Prefer original host (e.g. www.python-httpx.org) for accurate favicon matching
                        custom_domain = host if host else clean_host
            except Exception:
                pass

        return ProjectLinks(custom_domain=custom_domain, github_owner=github_owner, github_repo=github_repo)


def extract_target_sdk_generic(pkg_name: str, dep_names: List[str]) -> Optional[str]:
    """
    100% Dynamic & Generic Target SDK Extractor.
    Zero hardcoded frozensets, zero framework names, zero noise tokens.
    Works across Python, TypeScript/JavaScript, Ruby, Rust, and Java/Kotlin.
    """
    pkg_clean = pkg_name.lower().strip()
    if not pkg_clean or not dep_names:
        return None

    clean_deps = [d.lower().strip() for d in dep_names if d]
    if ":" not in pkg_clean and any(":" in d for d in clean_deps):
        clean_deps = [d.split(":")[-1] if ":" in d else d for d in clean_deps]

    host_prefix = ""
    for dep in clean_deps:
        if dep != pkg_clean:
            # Check if dep itself is a prefix of pkg_clean (e.g. 'tokio' in 'tokio-postgres', 'django' in 'django-redis')
            for delim in ("-", "/", ".", ":", "_"):
                if pkg_clean.startswith(dep + delim):
                    boundary_prefix = dep + delim
                    if len(boundary_prefix) > len(host_prefix):
                        host_prefix = boundary_prefix

            # Or common prefix between siblings (e.g. 'langchain-nomic' & 'langchain-core' -> 'langchain-')
            prefix = os.path.commonprefix([pkg_clean, dep])
            for delim in ("-", "/", ".", ":", "_"):
                if delim in prefix:
                    boundary_prefix = prefix[:prefix.rfind(delim) + 1]
                    if len(boundary_prefix) > len(host_prefix):
                        host_prefix = boundary_prefix

    if not host_prefix:
        return None

    remainder = pkg_clean[len(host_prefix):]
    host_base = host_prefix.rstrip("-/.:_")
    ext_deps = [
        d for d in clean_deps
        if not d.startswith(host_prefix) and d != host_base and not (":" in d and d.split(":")[-1] == host_base)
    ]

    if not remainder or not ext_deps:
        return None

    remainder_tokens = [t for t in re.split(r"[-_/.:]+", remainder) if len(t) >= 3]

    for dep in ext_deps:
        dep_clean = dep.replace("@", "").replace("/", "-").replace("_", "-").replace(":", "-").replace(".", "-")
        dep_tokens = [token for token in dep_clean.split("-") if len(token) >= 3]

        for rt in remainder_tokens:
            if any(rt in dt or dt in rt for dt in dep_tokens):
                return dep

    return None


class PyPIResponse(BaseModel):
    info: dict = Field(default_factory=dict)

    def extract_target_sdk(self, raw_pkg_name: str) -> Optional[str]:
        requires = self.info.get("requires_dist") or []
        if not requires:
            return None

        dep_names = []
        for r in requires:
            m = re.match(r"^([A-Za-z0-9_.-]+)", r.strip())
            if m:
                dep_names.append(m.group(1).lower())

        return extract_target_sdk_generic(raw_pkg_name, dep_names)

    def extract_links(self) -> ProjectLinks:
        urls: list[str] = []
        if isinstance(self.info, dict):
            if self.info.get("home_page"):
                urls.append(str(self.info["home_page"]))
            if self.info.get("project_url"):
                urls.append(str(self.info["project_url"]))
            project_urls = self.info.get("project_urls")
            if isinstance(project_urls, dict):
                urls.extend(str(v) for v in project_urls.values() if v)
        return ProjectLinks.parse_urls_to_links(urls)


class NPMResponse(BaseModel):
    homepage: Optional[str] = None
    repository: Optional[dict | str] = None
    dependencies: Optional[dict[str, str]] = None
    peerDependencies: Optional[dict[str, str]] = None
    dist_tags: Optional[dict[str, str]] = Field(default=None, alias="dist-tags")
    versions: Optional[dict[str, dict]] = None

    def extract_target_sdk(self, raw_pkg_name: str) -> Optional[str]:
        all_deps = list((self.peerDependencies or {}).keys()) + list((self.dependencies or {}).keys())
        if not all_deps and self.versions:
            latest_tag = (self.dist_tags or {}).get("latest")
            v_data = self.versions.get(latest_tag) if latest_tag else None
            if not v_data and self.versions:
                v_data = next(reversed(self.versions.values()))
            if isinstance(v_data, dict):
                all_deps.extend((v_data.get("peerDependencies") or {}).keys())
                all_deps.extend((v_data.get("dependencies") or {}).keys())
        if not all_deps:
            return None
        return extract_target_sdk_generic(raw_pkg_name, all_deps)

    def extract_links(self) -> ProjectLinks:
        urls: list[str] = []
        if self.homepage:
            urls.append(self.homepage)
        if isinstance(self.repository, dict):
            repo_url = self.repository.get("url")
            if repo_url and isinstance(repo_url, str):
                urls.append(repo_url)
        elif isinstance(self.repository, str):
            urls.append(self.repository)
        return ProjectLinks.parse_urls_to_links(urls)


class MavenResponse(BaseModel):
    response: dict = Field(default_factory=dict)
    dependencies: Optional[list[str]] = None
    pom_urls: Optional[list[str]] = None

    def extract_target_sdk(self, raw_pkg_name: str) -> Optional[str]:
        if not self.dependencies:
            return None
        return extract_target_sdk_generic(raw_pkg_name, self.dependencies)

    def extract_links(self) -> ProjectLinks:
        urls: list[str] = []
        if self.pom_urls:
            urls.extend(self.pom_urls)
        docs = self.response.get("docs", [])
        if isinstance(docs, list) and docs:
            first = docs[0]
            g = first.get("g", "")
            if g.startswith("com.github."):
                parts = g.split(".")
                if len(parts) >= 3:
                    urls.append(f"https://github.com/{parts[2]}")
        return ProjectLinks.parse_urls_to_links(urls)


class CratesIOResponse(BaseModel):
    crate: dict = Field(default_factory=dict)
    dependencies: Optional[list | dict] = None
    versions: Optional[list[dict]] = None

    def extract_target_sdk(self, raw_pkg_name: str) -> Optional[str]:
        dep_names = []
        if isinstance(self.dependencies, list):
            for d in self.dependencies:
                if isinstance(d, dict) and d.get("crate_id"):
                    dep_names.append(str(d["crate_id"]))
                elif isinstance(d, dict) and d.get("name"):
                    dep_names.append(str(d["name"]))
                elif isinstance(d, str):
                    dep_names.append(d)
        elif isinstance(self.dependencies, dict):
            dep_names.extend(self.dependencies.keys())
        if not dep_names:
            return None
        return extract_target_sdk_generic(raw_pkg_name, dep_names)

    def extract_links(self) -> ProjectLinks:
        urls: list[str] = []
        if isinstance(self.crate, dict):
            for k in ("repository", "homepage", "documentation"):
                val = self.crate.get(k)
                if val and isinstance(val, str):
                    urls.append(val)
        return ProjectLinks.parse_urls_to_links(urls)


class RubyGemsResponse(BaseModel):
    name: Optional[str] = None
    source_code_uri: Optional[str] = None
    homepage_uri: Optional[str] = None
    project_uri: Optional[str] = None
    bug_tracker_uri: Optional[str] = None
    dependencies: Optional[dict | list] = Field(default_factory=dict)

    def extract_target_sdk(self, raw_pkg_name: str) -> Optional[str]:
        dep_names = []
        if isinstance(self.dependencies, dict):
            runtime_deps = self.dependencies.get("runtime", [])
            if isinstance(runtime_deps, list):
                for d in runtime_deps:
                    if isinstance(d, dict) and "name" in d:
                        dep_names.append(str(d["name"]))
                    elif isinstance(d, str):
                        dep_names.append(d)
        elif isinstance(self.dependencies, list):
            for d in self.dependencies:
                if isinstance(d, dict) and "name" in d:
                    dep_names.append(str(d["name"]))
                elif isinstance(d, str):
                    dep_names.append(d)
        if not dep_names:
            return None
        return extract_target_sdk_generic(raw_pkg_name, dep_names)

    def extract_links(self) -> ProjectLinks:
        urls: list[str] = []
        for u in (self.source_code_uri, self.homepage_uri, self.project_uri, self.bug_tracker_uri):
            if u and isinstance(u, str):
                urls.append(u)
        return ProjectLinks.parse_urls_to_links(urls)


PKG_MODELS = {
    "ts": NPMResponse,
    "py": PyPIResponse,
    "java": MavenResponse,
    "kotlin": MavenResponse,
    "rust": CratesIOResponse,
    "ruby": RubyGemsResponse,
}


class PKGInfo(BaseModel):
    dep_origin: str = ""
    count: int = 0
    raw_names: set[str] = Field(default_factory=set)
    manifest: str = ""
    origin_paths: set[str] = Field(default_factory=set)
    icon: Optional[str] = None

    def merge(self, other: PKGInfo) -> PKGInfo:
        if not isinstance(other, PKGInfo):
            raise TypeError(f"Expected PKGInfo, got {type(other).__name__}")
        self.count += other.count
        if not self.dep_origin and other.dep_origin:
            self.dep_origin = other.dep_origin
        if not self.manifest and other.manifest:
            self.manifest = other.manifest
        self.raw_names |= other.raw_names
        self.origin_paths |= other.origin_paths
        return self


def merge_pkg_dicts(target: dict[str, PKGInfo], source: dict[str, PKGInfo]) -> dict[str, PKGInfo]:
    for norm, info in source.items():
        if norm in target:
            target[norm].merge(info)
        else:
            target[norm] = PKGInfo(
                count=info.count,
                dep_origin=info.dep_origin,
                raw_names=set(info.raw_names),
                manifest=info.manifest,
                origin_paths=set(info.origin_paths),
            )
    return target


class Error(BaseModel):
    phase: str
    message: str
    retryable: str
    run_id: str = ""


class Event(BaseModel):
    job_id: str
    type: str
    ts: float
    seq: int
    data: Any
