import base64
import logging
import posixpath
import re
from typing import Optional
from urllib.parse import quote, quote_plus, unquote, urlparse
from bs4 import BeautifulSoup
import httpx
from app.client import GitHubAPIError, GraphGithubClient, is_github_rate_limited
from app.config import settings
from app.constants import is_generic_host
from app.queries import IMAGE_QUERY
from app.imaging import ImageProcessor
from app.reporting.attempts import record_attempt
from app.services.bucket import TokenBucket
from app.services.ratelimit import parse_retry_after
from app.sources.base import BaseStrategy
from app.sources.favicon import FaviconStrategy

log = logging.getLogger(__name__)

# Map ecosystems to GitHub repository language filters for Search API queries.
_GITHUB_SEARCH_LANGUAGES = {
    "py": "python",
    "python": "python",
    "ts": "javascript",
    "js": "javascript",
    "javascript": "javascript",
    "rust": "rust",
    "rs": "rust",
    "go": "go",
    "java": "java",
    "kotlin": "kotlin",
    "ruby": "ruby",
}

_GITHUB_SEARCH_BUCKET: Optional[TokenBucket] = None
_GITHUB_SEARCH_BUCKET_CONFIG: tuple[float, int] = (0.0, 0)


def get_github_search_bucket() -> TokenBucket:
    """Shared bucket for GitHub's separate Search API rate limit."""
    global _GITHUB_SEARCH_BUCKET, _GITHUB_SEARCH_BUCKET_CONFIG
    rps = max(0.001, float(settings.github_search_rps))
    burst = max(1, int(settings.github_search_burst))
    config = (rps, burst)
    if _GITHUB_SEARCH_BUCKET is None or _GITHUB_SEARCH_BUCKET_CONFIG != config:
        _GITHUB_SEARCH_BUCKET = TokenBucket(capacity=burst, fill_rate=rps)
        _GITHUB_SEARCH_BUCKET_CONFIG = config
    return _GITHUB_SEARCH_BUCKET

# Org avatars for these owners are language/tooling logos, not package logos.
GENERIC_AVATAR_ORGS = {"golang", "rust-lang", "rust-lang-nursery", "google", "golangci"}

_ASSET_NOISE_DIRS = {
    "tests", "test", "__test__", "__tests__", "fixture", "fixtures", "vendor",
    "node_modules", "examples", "example", "example-app", "demos", "demo",
    "fonts", "font", "third_party", "third-party", "deps", "dependencies", "lib",
}
_ASSET_NOISE_WORDS = (
    "diagram", "flowchart", "architecture", "screenshot", "preview", "workflow",
    "schema", "banner", "header", "benchmark", "sample", "sponsor", "badge",
    "shields.io", "glyphicons", "backicon", "logout", "logon",
)


def _asset_score(path: str, repo: str, alt: str = "", *, readme: bool = False) -> int:
    """Rank repository branding using identity, context and image format."""
    path = unquote(path).lower()
    parts = path.split("/")
    filename = parts[-1]
    if not filename.endswith((".svg", ".png", ".ico", ".webp", ".jpg", ".jpeg")):
        return 0
    if set(parts[:-1]) & _ASSET_NOISE_DIRS or any(
        term in f"{path} {alt.lower()}" for term in _ASSET_NOISE_WORDS
    ):
        return 0
    stem = filename.rsplit(".", 1)[0]
    compact = re.sub(r"[^a-z0-9]", "", repo.lower())
    stem_compact = re.sub(r"[^a-z0-9]", "", stem)
    alt_compact = re.sub(r"[^a-z0-9]", "", alt.lower())
    identity = len(compact) >= 3 and stem_compact in {
        compact, compact + "logo", "logo" + compact, compact + "icon",
    }
    branding = bool(re.search(r"(?:^|[-_.])(?:logo|brand|favicon|wordmark)(?:$|[-_.])", stem))
    # A README can describe any image using the project's name. That is not
    # branding evidence unless the asset itself or its caption identifies it
    # as a logo. In particular, diagrams and screenshots may have the same
    # project-name alt text as the actual brand mark.
    alt_branding = readme and len(compact) >= 3 and compact in alt_compact and bool(
        re.search(r"\b(?:logo|wordmark|brand mark|favicon)\b", alt.lower())
    )
    if alt_branding:
        identity = True
    if not (identity or branding):
        return 0
    if not readme and not identity and not (
        len(parts) == 1 or set(parts[:-1]) <= {"assets", "docs", "images", "img", ".github", "static", "public", "_static", "branding"}
    ):
        return 0
    return (
        (80 if identity else 45) + (35 if readme else 0)
        + (20 if filename.endswith(".svg") else 10 if filename.endswith(".png") else 0)
        + (10 if branding else 0)
    )


def _readme_assets(text: str, owner: str, repo: str) -> list[str]:
    """Extract ranked, repo-local logo images from Markdown and HTML."""
    candidates = []
    for match in re.finditer(r"!\[([^\]]*)\]\(\s*<?([^\s)>]+)>?(?:\s+[^)]*)?\)", text):
        candidates.append((match.group(2), match.group(1)))
    references = {
        match.group(1).lower(): match.group(2)
        for match in re.finditer(r"^\s*\[([^\]]+)\]:\s*<?([^\s>]+)>?", text, re.M)
    }
    for match in re.finditer(r"!\[([^\]]*)\]\[([^\]]*)\]", text):
        alt, ref = match.groups()
        if src := references.get((ref or alt).lower()):
            candidates.append((src, alt))
    for match in re.finditer(r"^\s*\.\. (?:image|figure)::\s*(\S+)(?:\n\s+:alt:\s*([^\n]+))?", text, re.M):
        candidates.append((match.group(1), match.group(2) or ""))
    for img in BeautifulSoup(text, "html.parser").find_all("img"):
        candidates.append((img.get("src") or "", img.get("alt") or ""))

    prefix = f"/{owner.lower()}/{repo.lower()}/"
    ranked: dict[str, int] = {}
    for src, alt in candidates:
        try:
            parsed = urlparse(src)
        except ValueError:
            continue
        if parsed.scheme or parsed.netloc:
            if parsed.scheme != "https" or not parsed.path.lower().startswith(prefix):
                continue
            relative = parsed.path[len(prefix):]
            if parsed.hostname == "github.com" and relative.startswith("blob/"):
                relative = relative[5:]
            elif parsed.hostname != "raw.githubusercontent.com":
                continue
            # Only use the repository's current branch or a simple branch ref.
            _, sep, path = relative.partition("/")
            if not sep:
                continue
        else:
            path = parsed.path
        path = posixpath.normpath(unquote(path).lstrip("/"))
        if path.startswith("../") or path == "..":
            continue
        score = _asset_score(path, repo, str(alt), readme=True)
        if score:
            ranked[path] = max(score, ranked.get(path, 0))
    return sorted(ranked, key=lambda path: (-ranked[path], len(path), path))


def _data_uri_bytes(uri: str) -> bytes:
    try:
        return base64.b64decode(uri.split(",", 1)[1])
    except Exception:
        return b""


def _topic_name(pkg_name: str, repo: str) -> str:
    """Return a bare GitHub Explore topic token.

    Go module paths and action coordinates contain slashes, which cannot be
    used as a single topic path segment. In those cases the repository name is
    the topic token.
    """
    name = (pkg_name or "").strip()
    if not name or "/" in name or ":" in name or name.startswith("@"):
        name = (repo or "").strip()
    name = name.split("@", 1)[0].strip()
    name = re.sub(r"/v[0-9]+$", "", name)
    return name.rsplit("/", 1)[-1].strip().lower()


class HeuristicStrategy(BaseStrategy):
    attempt_source = "github"

    def __init__(
        self,
        client: httpx.AsyncClient,
        processor: ImageProcessor,
        github_token: Optional[str] = None,
        url_cache: Optional[dict[str, str]] = None,
        ghc: Optional[GraphGithubClient] = None,
        favicon: Optional[FaviconStrategy] = None,
    ):
        super().__init__(client, processor, url_cache)
        self.github_token = github_token
        self.rest_rate_limited = False
        self.ghc = ghc or GraphGithubClient(token=github_token)
        self.favicon = favicon or FaviconStrategy(client, processor, self.url_cache)
        self.github_avatar_url = "https://github.com/{owner}.png?size=128"
        self.github_identicon_url = "https://github.com/identicons/{owner}.png?size=128"
        self.gh_cache: dict[str, str] = {}
        self._tree_cache: dict[str, Optional[tuple[str, str]]] = {}
        self._search_cache: dict[tuple[str, str], Optional[tuple[str, str, Optional[str]]]] = {}
        self._homepage_domains: dict[tuple[str, str], str] = {}
        self._resolved_repos: dict[tuple[str, str], tuple[str, str]] = {}

    def _record_canonical_repo(self, orig_owner: str, orig_repo: str, full_name: str) -> tuple[str, str]:
        if "/" in full_name:
            new_owner, new_repo = full_name.split("/", 1)
            new_owner, new_repo = new_owner.strip(), new_repo.strip()
            if new_owner and new_repo:
                pair = (new_owner, new_repo)
                self._resolved_repos[(orig_owner.lower(), orig_repo.lower())] = pair
                return pair
        return (orig_owner, orig_repo)

    def canonical_repo(self, owner: str, repo: str) -> tuple[str, str]:
        return self._resolved_repos.get((owner.lower(), repo.lower()), (owner, repo))

    def canonical_owner(self, owner: str, repo: str) -> str:
        return self.canonical_repo(owner, repo)[0]

    def _get_github_headers(self, accept: str = "application/vnd.github.v3+json") -> dict:
        headers = {"User-Agent": "logo-ext/1.0", "Accept": accept}
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        return headers

    async def _is_github_org(self, owner: str) -> bool:
        cache_key = f"gh_type:{owner.lower()}"
        if cache_key in self.gh_cache:
            return self.gh_cache[cache_key] == "Organization"
        try:
            gh_headers = self._get_github_headers()
            res = await self.client.get(
                f"https://api.github.com/users/{owner}",
                headers=gh_headers,
                follow_redirects=True,
            )
            if is_github_rate_limited(res):
                self.rest_rate_limited = True
            if res.status_code == 200:
                account_type = res.json().get("type", "")
                self.gh_cache[cache_key] = account_type
                return account_type == "Organization"
        except Exception as e:
            log.debug("Failed checking GitHub account type for %s: %s", owner, e)
        return False

    async def _resolve_redirected_repo(
        self,
        orig_owner: str,
        orig_repo: str,
        final_url: str,
        headers: dict,
    ) -> tuple[str, str]:
        """Extract canonical (owner, repo) after a GitHub 301/302 redirect."""
        eff_owner, eff_repo = self.canonical_repo(orig_owner, orig_repo)
        path = urlparse(str(final_url)).path

        repos_match = re.search(r"/repos/([^/]+)/([^/]+)/git/trees/", path)
        if repos_match:
            new_owner, new_repo = repos_match.group(1), repos_match.group(2)
            return self._record_canonical_repo(orig_owner, orig_repo, f"{new_owner}/{new_repo}")

        id_match = re.search(r"/repositories/(\d+)/git/trees/", path)
        if id_match and (eff_owner.lower(), eff_repo.lower()) == (orig_owner.lower(), orig_repo.lower()):
            repo_id = id_match.group(1)
            meta = await self.client.get(
                f"https://api.github.com/repositories/{repo_id}",
                headers=headers,
                follow_redirects=True,
            )
            if is_github_rate_limited(meta):
                self.rest_rate_limited = True
            if meta.status_code == 200:
                full_name = (meta.json() or {}).get("full_name") or ""
                return self._record_canonical_repo(orig_owner, orig_repo, full_name)
        return eff_owner, eff_repo

    async def fetch_logo_candidates(self, owner: str, repo: str) -> Optional[tuple[str, str]]:
        """Discovers repo logo assets recursively via Git Trees API and ranks candidates."""
        eff_owner, eff_repo = self.canonical_repo(owner, repo)
        cache_key = f"{eff_owner.lower()}/{eff_repo.lower()}"
        if cache_key in self._tree_cache:
            return self._tree_cache[cache_key]

        url = f"https://api.github.com/repos/{eff_owner}/{eff_repo}/git/trees/HEAD?recursive=1"
        gh_headers = self._get_github_headers()

        try:
            response = await self.client.get(url, headers=gh_headers, follow_redirects=True)
            if is_github_rate_limited(response):
                self.rest_rate_limited = True
            if response.status_code != 200:
                self._tree_cache[cache_key] = None
                return None
            if getattr(response, "history", None) or (getattr(response, "url", None) and str(response.url) != url):
                eff_owner, eff_repo = await self._resolve_redirected_repo(
                    owner, repo, str(response.url), gh_headers
                )
                cache_key = f"{eff_owner.lower()}/{eff_repo.lower()}"
                if cache_key in self._tree_cache:
                    return self._tree_cache[cache_key]
            tree = response.json().get("tree", [])
            candidates: list[tuple[int, str]] = []
            for item in tree:
                if item.get("type") != "blob":
                    continue
                path = item.get("path", "")
                score = _asset_score(path, eff_repo)
                if score > 0:
                    candidates.append((score, path))

            candidates.sort(key=lambda x: (-x[0], len(x[1]), x[1]))
            for _, image_path in candidates[:5]:
                raw_url = f"https://raw.githubusercontent.com/{eff_owner}/{eff_repo}/HEAD/{image_path}"
                icon = await self._fetch_image(raw_url)
                if icon:
                    log.info("✓ Icon hit for %s/%s via repo tree asset (%s)", eff_owner, eff_repo, image_path)
                    res = (icon, raw_url)
                    self._tree_cache[cache_key] = res
                    return res
        except Exception as e:
            log.debug("Failed fetching tree for %s/%s: %s", eff_owner, eff_repo, e)
        self._tree_cache[cache_key] = None
        return None

    async def resolve_topics(self, pkg_name: str) -> Optional[tuple[str, str, str]]:
        topics_url = f"https://raw.githubusercontent.com/github/explore/main/topics/{pkg_name}/{pkg_name}.png"
        icon = await self._fetch_image(topics_url)
        if icon:
            log.info("✓ Icon hit for %r via topics", pkg_name)
            return icon, "github_topic", topics_url
        return None

    async def resolve_graphql(self, owner: str, repo: str, pkg_name: str = "") -> Optional[tuple[str, str, str]]:
        payload = {
            "query": IMAGE_QUERY,
            "variables": {
                "owner": owner,
                "name": repo,
            },
        }
        try:
            result = await self.ghc.execute(payload)
        except GitHubAPIError as e:
            log.debug("GraphQL image probe failed for %s/%s: %s", owner, repo, e)
            return None
        data = (result or {}).get("repository") or {}

        if data:
            eff_owner, eff_repo = self._record_canonical_repo(
                owner, repo, data.get("nameWithOwner") or ""
            )
            homepage = data.get("homepageUrl") or ""
            homepage_domain = urlparse(homepage).netloc
            if not homepage_domain or is_generic_host(homepage_domain):
                homepage_domain = ""
            self._homepage_domains[(eff_owner.lower(), eff_repo.lower())] = homepage_domain
            targets = ["logo_root", "logo_assets", "logo_docs", "logo_github"]
            for target in targets:
                dest = data.get(target)
                if dest and isinstance(dest, dict) and dest.get("text"):
                    probe_url = f"https://github.com/{eff_owner}/{eff_repo}/blob/HEAD/{target}.svg"
                    data_uri = self.processor.to_data_uri(
                        dest["text"].encode("utf-8"),
                        "image/svg+xml",
                        source=f"github:{eff_owner}/{eff_repo}:{target}",
                    )
                    if data_uri and self.accept_image(data_uri, probe_url):
                        log.info("✓ Icon hit for %r via repo GraphQL probe (%s)", pkg_name or eff_repo, target)
                        return data_uri, "github_repo_probe", probe_url

            readme = next(
                (data[key]["text"] for key in ("readme", "readme_lower", "readme_rst")
                 if isinstance(data.get(key), dict) and data[key].get("text")),
                "",
            )
            for path in _readme_assets(readme, eff_owner, eff_repo)[:5]:
                url = f"https://raw.githubusercontent.com/{eff_owner}/{eff_repo}/HEAD/{quote(path)}"
                icon = await self._fetch_image(url)
                if icon:
                    log.info("✓ Icon hit for %r via README asset (%s)", pkg_name or eff_repo, url)
                    return icon, "github_readme", url

            if data.get("usesCustomOpenGraphImage"):
                og_url = data.get("openGraphImageUrl")
                if og_url:
                    icon = await self._fetch_image(og_url)
                    if icon:
                        log.info("✓ Icon hit for %r via custom OpenGraph (%s)", pkg_name or repo, og_url)
                        return icon, "github_opengraph", og_url

        return None

    async def search_repo(
        self, pkg_name: str, dep_origin: str = ""
    ) -> Optional[tuple[str, str, Optional[str]]]:
        """Search GitHub for repositories when registry metadata has missing/placeholder URLs. Returns (owner, repo, homepage_domain)."""
        cache_key: tuple[str, str] = ("", "")
        try:
            bare_name = pkg_name.split(":")[-1]
            if bare_name.startswith("@") and "/" in bare_name:
                bare_name = bare_name.split("/", 1)[1]
            clean_name = bare_name.split("@")[0].strip().lower()
            if not clean_name:
                return None
            language = _GITHUB_SEARCH_LANGUAGES.get((dep_origin or "").strip().lower(), "")
            cache_key = (clean_name, language)
            if cache_key in self._search_cache:
                return self._search_cache[cache_key]

            query = f"{quote_plus(clean_name)}+in:name"
            if language:
                query += f"+language:{language}"
            search_url = f"https://api.github.com/search/repositories?q={query}&sort=stars"
            gh_headers = self._get_github_headers()
            search_bucket = get_github_search_bucket()
            await search_bucket.acquire()
            res_search = await self.client.get(search_url, headers=gh_headers)
            if res_search.status_code == 200:
                items = res_search.json().get("items", [])
                for item in items:
                    item_name = item.get("name", "").lower()
                    if item_name in (clean_name, clean_name.replace("-", "_"), clean_name.replace("_", "-")):
                        owner = item["owner"]["login"]
                        repo = item["name"]
                        custom_domain = None
                        if item.get("homepage"):
                            parsed_hp = urlparse(item["homepage"]).netloc
                            if parsed_hp and not is_generic_host(parsed_hp):
                                custom_domain = parsed_hp
                        res = (owner, repo, custom_domain)
                        self._search_cache[cache_key] = res
                        return res
            elif is_github_rate_limited(res_search):
                self.rest_rate_limited = True
                headers = getattr(res_search, "headers", None) or {}
                retry_after = parse_retry_after(
                    headers.get("Retry-After") or headers.get("retry-after")
                )
                if retry_after:
                    search_bucket.block(min(retry_after, 60.0))
                log.warning("GitHub search rate limited (HTTP %d) for query %r", res_search.status_code, clean_name)
        except Exception as e:
            log.debug("GitHub search fallback failed for %s: %s", pkg_name, e)
        self._search_cache[cache_key] = None
        return None

    async def resolve_avatar(self, owner: str, pkg_name: str = "") -> Optional[tuple[str, str, str]]:
        if owner.lower() in GENERIC_AVATAR_ORGS:
            log.debug("Skipping generic organization avatar for %r (%s)", pkg_name or owner, owner)
            return None
        if not await self._is_github_org(owner):
            log.debug("Skipping avatar for %r: %s is a personal User account", pkg_name or owner, owner)
            return None
        avatar_url = self.github_avatar_url.format(owner=owner)
        icon = await self._fetch_image(avatar_url)
        if not icon:
            return None
        identicon = await self._fetch_image(self.github_identicon_url.format(owner=owner))
        if not identicon:
            log.info("Skipping unverifiable GitHub avatar for %r (%s)", pkg_name or owner, owner)
            return None
        if self.processor.same_pixels(_data_uri_bytes(icon), _data_uri_bytes(identicon)):
            record_attempt(
                "github",
                url=avatar_url,
                status="rejected_default_avatar",
                validation_reason="rejected_default_github_avatar",
            )
            log.info("Skipping default GitHub avatar for %r (%s)", pkg_name or owner, owner)
            return None
        log.info("✓ Icon hit for %r via GitHub organization avatar (%s)", pkg_name or owner, owner)
        return icon, "github_org_avatar", avatar_url

    async def resolve(self, owner: str, repo: str, pkg_name: str = "") -> Optional[tuple[str, str, str]]:
        """Resolves package to icon via GitHub GraphQL probes, topics, tree assets, or homepage favicon."""
        self._homepage_domains.pop((owner.lower(), repo.lower()), None)

        # 1. GraphQL probes against the actual repository
        res_gql = await self.resolve_graphql(owner, repo, pkg_name)
        eff_owner, eff_repo = self.canonical_repo(owner, repo)
        homepage_domain = self._homepage_domains.pop(
            (eff_owner.lower(), eff_repo.lower()), ""
        )
        if res_gql:
            return res_gql

        # 2. Topics (name-only fallback)
        topic_name = _topic_name(pkg_name, repo)
        if topic_name:
            res_topic = await self.resolve_topics(topic_name)
            if res_topic:
                return res_topic

        # 3. Git Tree scan (using canonical owner/repo if GraphQL reported a move)
        res_tree = await self.fetch_logo_candidates(eff_owner, eff_repo)
        if res_tree:
            icon, url = res_tree
            return icon, "github_repo_tree", url

        # 4. Homepage favicon only after repo assets, preferring homepage SVGs
        if homepage_domain:
            res_fav = await self.favicon.resolve_domain(homepage_domain, pkg_name)
            if res_fav:
                return res_fav

        return None
