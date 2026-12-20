import json
import os
import re
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings
from dotenv import load_dotenv


backend_root = Path(__file__).resolve().parent.parent
if os.environ.get("ENV", "").strip().lower() == "dev" and (backend_root / ".env.dev").exists():
    env_file = backend_root / ".env.dev"
elif (backend_root / ".env").exists():
    env_file = backend_root / ".env"
else:
    env_file = backend_root / ".env.dev"
load_dotenv(env_file)


# Default per-host limits: host -> (requests per second, burst capacity).
# Override these from RATE_LIMITS or RATE_LIMIT_OVERRIDES (JSON).
DEFAULT_RATE_LIMITS: dict[str, list[float]] = {
    "crates.io": [1.0, 1],
    "api.iconify.design": [5.0, 10],
    "cdn.jsdelivr.net": [15.0, 20],
    "cdn.simpleicons.org": [15.0, 20],
    "registry.npmjs.org": [15.0, 20],
    "api.github.com": [2.0, 5],
    "raw.githubusercontent.com": [10.0, 10],
    "github.com": [5.0, 5],
    "t1.gstatic.com": [10.0, 10],
    "search.maven.org": [5.0, 5],
    "repo1.maven.org": [5.0, 5],
    "pypi.org": [10.0, 10],
    "rubygems.org": [5.0, 5],
}


_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9.-]+$")


def sanitize_public_url(value: Any) -> str:
    """Return a clean http(s) base URL, ignoring accidentally pasted extra lines."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    # Environment editors sometimes receive pasted multi-line values. Keep the
    # first URL token instead of leaking trailing text into redirects.
    candidate = raw.split(None, 1)[0]
    try:
        parts = urlsplit(candidate)
    except ValueError:
        return ""
    if parts.scheme not in {"http", "https"} or not parts.netloc or not parts.hostname:
        return ""
    if parts.username or parts.password:
        return ""
    host = parts.hostname
    if ":" not in host and not _HOSTNAME_RE.fullmatch(host):
        return ""
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _coerce_rate_limits(value: Any) -> dict[str, list[float]]:
    """Accept a JSON string or dict and normalize it to host -> [rate, burst]."""
    if value is None or value == "":
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("rate limits must be valid JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("rate limits must be a JSON object")

    normalized: dict[str, list[float]] = {}
    for raw_host, raw_limit in value.items():
        host = str(raw_host).strip().lower()
        if not host:
            continue
        if isinstance(raw_limit, dict):
            raw_limit = [raw_limit.get("rate"), raw_limit.get("burst")]
        if not isinstance(raw_limit, (list, tuple)) or len(raw_limit) != 2:
            raise ValueError(
                f"rate limit for {host!r} must be [requests_per_second, burst]"
            )
        rate = float(raw_limit[0])
        burst = int(raw_limit[1])
        if rate <= 0 or burst < 1:
            raise ValueError(
                f"rate limit for {host!r} must have rate > 0 and burst >= 1"
            )
        normalized[host] = [rate, burst]
    return normalized


class Settings(BaseSettings):
    port: int = 8000
    host: str = "0.0.0.0"
    mongo_uri: Optional[str] = None
    mongo_db_name: str = "my_mongodb"
    frontend_url: str = ""
    max_concurrent_repo_scans: int = 5
    max_concurrent_icon_resolves: int = 10
    github_graphql_batch_size: int = 5
    personal_max_concurrent_repo_scans: int = Field(10, ge=1)
    personal_max_concurrent_icon_resolves: int = Field(20, ge=1)
    personal_github_graphql_batch_size: int = Field(10, ge=1)
    large_repo_disk_usage_kb: int = 15_000
    max_tarball_bytes: int = 15 * 1024 * 1024
    # Hard caps for untrusted page assets so a tarpit or huge asset cannot
    # buffer an unbounded response into RAM.
    max_image_bytes: int = 5 * 1024 * 1024
    max_html_bytes: int = 5 * 1024 * 1024
    request_timeout_seconds: float = 10.0
    runs_dir: str = str(Path(__file__).resolve().parent.parent / "data" / "runs")
    persist_run_reports: bool = False
    # Set ICON_CACHE_READ=false for a cold benchmark: reads are skipped, but
    # successful resolutions are still written so normal warm runs are unaffected.
    icon_cache_read: bool = True
    negative_cache_ttl_seconds: int = 7 * 24 * 3600
    negative_cache_version: int = 1

    # Offline-learned artifact applied by the runtime (see app/services/ml_runtime.py).
    # off    -- never load or apply it
    # shadow -- compute would-be decisions and record them, change no output
    # active -- apply family aliases and reject learned generic placeholder icons
    ml_mode: str = "off"
    ml_artifact_path: str = str(Path(__file__).resolve().parent / "data" / "ml_runtime.json")
    ops_user: str = ""
    ops_password: str = ""
    app_public_url:str = ""

    # Contact & upstream policy identity
    crates_contact_email: str = "dineshthumma15@gmail.com"
    app_repo_url: str = "https://github.com/DineshThumma9/LibCloud"

    # Rate limiting. Configure these from the environment / .env file.
    rate_limits: dict[str, list[float]] = Field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_RATE_LIMITS.items()}
    )
    rate_limit_overrides: dict[str, list[float]] = Field(default_factory=dict)
    rate_limit_default_rps: float = 10.0
    rate_limit_default_burst: int = 10
    # GitHub Search API has its own 30 requests/minute cap, separate from the
    # core 5,000/hour quota that api.github.com normally runs under.
    github_search_rps: float = 0.4
    github_search_burst: int = 3
    personal_github_rps: float = Field(4.0, gt=0)
    personal_github_burst: int = Field(10, ge=1)
    github_max_concurrent_requests: int = Field(30, ge=1, le=100)
    rate_limit_max_retries: int = 3
    rate_limit_backoff_base_seconds: float = 1.0
    rate_limit_backoff_max_seconds: float = 30.0

    github_client_id: Optional[str] = None 
    github_client_secret: Optional[str] = None 
    oauth_session_secret: Optional[str] = None 
    

    @field_validator("port", mode="before")
    @classmethod
    def parse_port(cls, v):
        if isinstance(v, str) and not v.strip():
            return 8000
        return v

    @field_validator("ml_mode", mode="before")
    @classmethod
    def parse_ml_mode(cls, v):
        mode = str(v or "off").strip().lower()
        if mode not in {"off", "shadow", "active"}:
            raise ValueError("ml_mode must be one of: off, shadow, active")
        return mode

    @field_validator("rate_limits", "rate_limit_overrides", mode="before")
    @classmethod
    def parse_rate_limits(cls, v):
        return _coerce_rate_limits(v)

    @field_validator("app_public_url", "frontend_url", mode="before")
    @classmethod
    def normalize_public_url(cls, v):
        return sanitize_public_url(v)

    @field_validator(
        "github_client_id",
        "github_client_secret",
        "oauth_session_secret",
        mode="before",
    )
    @classmethod
    def strip_oauth_credentials(cls, v):
        if v is None:
            return None
        return str(v).strip() or None

    def effective_rate_limits(self) -> dict[str, tuple[float, int]]:
        """Default host limits with RATE_LIMIT_OVERRIDES applied."""
        limits = {host: (float(rate), int(burst)) for host, (rate, burst) in self.rate_limits.items()}
        for host, (rate, burst) in self.rate_limit_overrides.items():
            limits[host] = (float(rate), int(burst))
        return limits

    def get_mongo_uri(self) -> str:
        raw_uri = (self.mongo_uri or os.environ.get("MONGO_URI", "")).strip()
        if raw_uri.startswith(("mongodb://", "mongodb+srv://")):
            return raw_uri

        user = os.environ.get("MONGO_INITDB_ROOT_USERNAME", "").strip()
        pwd = os.environ.get("MONGO_INITDB_ROOT_PASSWORD", "").strip()
        host = os.environ.get("MONGO_HOST", "localhost").strip()
        port = os.environ.get("MONGO_PORT", "27017").strip()
        db = self.mongo_db_name

        if user and pwd:
            return f"mongodb://{user}:{pwd}@{host}:{port}/{db}?authSource=admin"
        return f"mongodb://{host}:{port}/{db}"


settings = Settings()
