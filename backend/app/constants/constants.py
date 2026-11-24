import re 
from .languages import (
    NOISE_ACTIONS,
    NOISE_GO,
    NOISE_JAVA,
    NOISE_KOTLIN,
    NOISE_PYTHON,
    NOISE_RUBY,
    NOISE_RUST,
    NOISE_TS,
    NORM_ACTIONS,
    NORM_GO,
    NORM_JAVA,
    NORM_KOTLIN,
    NORM_PY,
    NORM_RUBY,
    NORM_RUST,
    NORM_TS,
) 






# Spring convention: family prefixes and role words carry no brand, so extract
# the subject (data-redis -> Redis, session-data-redis -> Redis). Unknown
# subjects are returned as-is and stay unnormalized instead of falling back to
# the family.
_SPRING_PREFIXES = (
    "spring-boot-starter-",
    "spring-cloud-starter-",
    "spring-ai-starter-",
    "spring-boot-",
    "spring-cloud-",
    "spring-ai-",
    "spring-session-",
    "starter-",
)

_SPRING_ROLE_TOKENS = frozenset({
    "starter", "data", "session", "model", "models",
    "reactive", "client", "server", "resource",
    "web", "webflux", "webmvc", "validation", "actuator", "aop", "cache",
    "batch", "quartz", "mail", "jdbc", "r2dbc", "rest",
    "test", "devtools", "parent", "autoconfigure",
    "stream", "bus", "discovery", "config", "circuitbreaker", "reactor",
    "function", "task", "contract", "verifier",
})

_SPRING_SUBJECTS = {
    "redis": "Redis",
    "mongodb": "MongoDB",
    "neo4j": "Neo4j",
    "elasticsearch": "Elasticsearch",
    "cassandra": "Apache Cassandra",
    "couchbase": "Couchbase",
    "solr": "Solr",
    "jpa": "JPA / Hibernate",
    "security": "Spring Security",
    "oauth2": "OAuth2",
    "amqp": "RabbitMQ",
    "rabbit": "RabbitMQ",
    "graphql": "GraphQL",
    "kafka": "Apache Kafka",
    "flyway": "Flyway",
    "docker-compose": "Docker",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "google-genai": "Gemini",
    "mistral": "Mistral",
    "mistralai": "Mistral",
    "ollama": "Ollama",
    "huggingface": "Hugging Face",
    "consul": "Consul",
    "vault": "Vault",
    "kubernetes": "Kubernetes",
    "aws": "AWS SDK",
}

# Canonical names clean_pkg can produce; registered as Java/Kotlin NORM entries.
SPRING_SUBJECT_NAMES = frozenset(_SPRING_SUBJECTS.values())


def _split_colon(x):
    artifact = x.split(":")[-1].strip()

    for prefix in _SPRING_PREFIXES:
        if not artifact.startswith(prefix):
            continue

        remainder = artifact[len(prefix):]
        if not remainder:
            return artifact

        tokens = [t for t in remainder.split("-") if t]
        subject = "-".join(t for t in tokens if t not in _SPRING_ROLE_TOKENS)
        return _SPRING_SUBJECTS.get(subject, subject or remainder)

    return artifact

_strip = lambda x: x.strip()


def _ts_pkg(x: str) -> str:
    # Keep the scope in the cleaned/grouping key. Unknown scopes must not
    # collapse onto generic leaves such as `core`, `cli`, or `sdk`.
    return x.strip()


def _go_pkg(x: str) -> str:
    name = re.sub(r"/v[0-9]+$", "", x.strip())
    parts = [p for p in name.split("/") if p]
    if len(parts) >= 3 and "." in parts[0]:
        return parts[2]
    return parts[-1] if parts else name


clean_pkg = {
    "ts": _ts_pkg,
    "java": _split_colon,
    "kotlin": _split_colon,
    "actions": lambda x: x.split("@")[0].strip(),
    "py": lambda x: re.sub(r'\[.*\]', '', x).strip(),
    "go": _go_pkg,
    "rust": _strip,
    "ruby": _strip,
}

# Family rules for plural package names. Patterns are tested per candidate,
# after an exact match for that same candidate, so a fully qualified scope or
# module path wins over a generic leaf.
_JAVA_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^firebase-"), "Firebase"),
    (re.compile(r"^androidx\.compose\.material3"), "Material Design"),
    (re.compile(r"^androidx\."), "Android"),
    (re.compile(r"^com\.google\.android\.material"), "Material Design"),
    (re.compile(r"^io\.ktor"), "Ktor"),
    (re.compile(r"^com\.squareup"), "Square"),
    (re.compile(r"^org\.jetbrains\.kotlinx:kotlinx-coroutines"), "Kotlin"),
    (re.compile(r"^org\.jetbrains\.kotlinx:kotlinx-serialization"), "Kotlin"),
    (re.compile(r"^org\.apache\.spark"), "Apache Spark"),
    (re.compile(r"^com\.mapbox"), "Mapbox"),
    (re.compile(r"^org\.flywaydb($|[:.])"), "Flyway"),
    (re.compile(r"^flyway($|-)"), "Flyway"),
    (re.compile(r"^org\.apache\.pdfbox($|[:.])"), "Apache PDFBox"),
    (re.compile(r"^pdfbox($|-)"), "Apache PDFBox"),
    (re.compile(r"^org\.apache\.tika($|[:.])"), "Apache Tika"),
    (re.compile(r"^tika($|-)"), "Apache Tika"),
    (re.compile(r"^io\.micrometer($|[:.])"), "Micrometer"),
    (re.compile(r"^micrometer($|-)"), "Micrometer"),
    (re.compile(r"^io\.zipkin($|[:.])"), "Zipkin"),
    (re.compile(r"^zipkin($|-)"), "Zipkin"),
    (re.compile(r"^net\.logstash($|[:.])"), "Logstash"),
    (re.compile(r"^logstash($|-)"), "Logstash"),
    (re.compile(r"^org\.junit($|[:.])"), "JUnit"),
    (re.compile(r"^junit($|-)"), "JUnit"),
    (re.compile(r"^io\.opentelemetry($|[:.])"), "OpenTelemetry"),
    (re.compile(r"^opentelemetry($|-)"), "OpenTelemetry"),
    (re.compile(r"^software\.amazon\.awssdk($|[:.])"), "AWS SDK"),
]

NORM_PATTERNS: dict[str, list[tuple[re.Pattern, str]]] = {
    "actions": [
        (re.compile(r"^actions/"), "GitHub Actions"),
        (re.compile(r"^docker/"), "Docker"),
        (re.compile(r"^azure/"), "Azure"),
        (re.compile(r"^aws-actions/"), "AWS SDK"),
        (re.compile(r"^google-github-actions/"), "Google Cloud"),
        (re.compile(r"^pnpm/"), "pnpm"),
        (re.compile(r"^oven-sh/"), "Bun"),
        (re.compile(r"^github/codeql-action($|/)"), "CodeQL"),
        (re.compile(r"^dtolnay/"), "Rust"),
        (re.compile(r"^swatinem/"), "Rust"),
        (re.compile(r"^codecov/"), "Codecov"),
        (re.compile(r"^gradle/"), "Gradle"),
    ],
    "ts": [
        (re.compile(r"^eslint-plugin-"), "ESLint"),
        (re.compile(r"^eslint-config-"), "ESLint"),
        (re.compile(r"^prettier-plugin-"), "ESLint"),
        (re.compile(r"^react-native($|-)"), "React Native"),
        (re.compile(r"^react-"), "React"),
        (re.compile(r"^babel($|-)"), "Babel"),
        (re.compile(r"^@babel/"), "Babel"),
        (re.compile(r"^webpack($|-)"), "Webpack"),
        (re.compile(r"^css($|-)"), "CSS"),
        (re.compile(r"^@csstools/"), "CSS"),
        (re.compile(r"^postcss($|-)"), "PostCSS"),
        (re.compile(r"^@apollo/"), "Apollo GraphQL"),
        (re.compile(r"^apollo($|-)"), "Apollo GraphQL"),
        (re.compile(r"^@apollographql/"), "Apollo GraphQL"),
        (re.compile(r"^hardhat($|-)"), "Hardhat"),
        (re.compile(r"^@nomiclabs/"), "Hardhat"),
        (re.compile(r"^@nomicfoundation/"), "Hardhat"),
        (re.compile(r"^@openzeppelin/"), "OpenZeppelin"),
        (re.compile(r"^@rolldown/"), "Rolldown"),
        (re.compile(r"^@supabase/"), "Supabase"),
        (re.compile(r"^@remix-run/"), "Remix"),
        (re.compile(r"^solana($|-)"), "Solana"),
        (re.compile(r"^vite-plugin-"), "Vite"),
        (re.compile(r"^@vitejs/plugin-"), "Vite"),
        (re.compile(r"^expo($|-)"), "Expo"),
        (re.compile(r"^firebase($|-)"), "Firebase"),
        (re.compile(r"^jest($|-)"), "Jest"),
        (re.compile(r"^solidity($|[-_])"), "Solidity"),
        (re.compile(r"^ethereumjs($|-)"), "Ethereum"),
        (re.compile(r"^gulp($|-)"), "Gulp"),
        (re.compile(r"^grunt($|-)"), "Grunt"),
        (re.compile(r"^karma($|-)"), "Karma"),
        (re.compile(r"^rollup($|-)"), "Rollup"),
        (re.compile(r"^passport($|-)"), "Passport"),
        (re.compile(r"^vite($|-)"), "Vite"),
        (re.compile(r"^eslint($|-)"), "ESLint"),
        (re.compile(r"^@testing-library/"), "Testing Library"),
        (re.compile(r"^@modelcontextprotocol/"), "MCP"),
        (re.compile(r"^@azure/"), "Azure"),
        (re.compile(r"^@tauri-apps/"), "Tauri"),
        (re.compile(r"^@shopify/"), "Shopify"),
        (re.compile(r"^@ai-sdk/"), "Vercel AI SDK"),
        (re.compile(r"^@cloudflare/"), "Cloudflare"),
        (re.compile(r"^@tiptap/"), "Tiptap"),
        (re.compile(r"^@protobufjs/"), "Protocol Buffers"),
        (re.compile(r"^@mantine/"), "Mantine"),
        (re.compile(r"^@tensorflow/"), "TensorFlow"),
        (re.compile(r"^@google/(genai|generative-ai)$"), "Google Gemini"),
    ],
    "rust": [
        (re.compile(r"^solana($|[-_])"), "Solana"),
        (re.compile(r"^spl[-_]"), "Solana"),
        (re.compile(r"^solana[-_]"), "Solana"),
        (re.compile(r"^anchor[-_]"), "Anchor"),
        (re.compile(r"^tokio[-_]"), "Tokio"),
        (re.compile(r"^actix[-_]"), "Actix"),
        (re.compile(r"^tauri[-_]"), "Tauri"),
        (re.compile(r"^serde[-_]?"), "Serde"),
    ],
    "py": [
        (re.compile(r"^requests-"), "requests"),
        (re.compile(r"^firebase($|-)"), "Firebase"),
        (re.compile(r"^django($|-)"), "Django"),
    ],
    "ruby": [
        (re.compile(r"^cocoapods($|-)"), "CocoaPods"),
    ],
    "java": _JAVA_PATTERNS,
    "kotlin": _JAVA_PATTERNS,
    "go": [
        (re.compile(r"^golang\.org/x/"), "Go"),
        (re.compile(r"^google\.golang\.org/protobuf"), "Protocol Buffers"),
        (re.compile(r"^google\.golang\.org/grpc"), "gRPC"),
        (re.compile(r"^google\.golang\.org/genproto"), "Protocol Buffers"),
        (re.compile(r"^github\.com/go-openapi/"), "OpenAPI"),
        (re.compile(r"^modernc\.org/"), "ModernC"),
        (re.compile(r"^go\.opentelemetry\.io/"), "OpenTelemetry"),
        (re.compile(r"^github\.com/prometheus/"), "Prometheus"),
        (re.compile(r"^github\.com/(docker|moby)/"), "Docker"),
        (re.compile(r"^k8s\.io/"), "Kubernetes"),
        (re.compile(r"^sigs\.k8s\.io/"), "Kubernetes"),
        (re.compile(r"^github\.com/aws/aws-sdk-go"), "AWS SDK"),
        (re.compile(r"^go\.mongodb\.org/"), "MongoDB"),
    ],
}



pkg_to_lang = {
    # Python manifests & lock files
    "pyproject.toml": "py",
    "requirements.txt": "py",
    "Pipfile": "py",
    "Pipfile.lock": "py",
    "poetry.lock": "py",
    "uv.lock": "py",
    "setup.py": "py",
    "setup.cfg": "py",
    # JS/TS manifests & lock files
    "package.json": "ts",
    "package-lock.json": "ts",
    "yarn.lock": "ts",
    "pnpm-lock.yaml": "ts",
    "bun.lockb": "ts",
    # Java / Maven
    "pom.xml": "java",
    "build.gradle": "java",
    # Kotlin
    "build.gradle.kts": "kotlin",
    # Go
    "go.mod": "go",
    "go.sum": "go",
    # Rust
    "Cargo.toml": "rust",
    "Cargo.lock": "rust",
    # Ruby
    "Gemfile": "ruby",
    "Gemfile.lock": "ruby",
}




NOISE = {
    "java": NOISE_JAVA,
    "py": NOISE_PYTHON,
    "ts": NOISE_TS,
    "actions": NOISE_ACTIONS,
    "kotlin": NOISE_KOTLIN,
    "go": NOISE_GO,
    "rust": NOISE_RUST,
    "ruby": NOISE_RUBY,
}

ALL_NOISE: set[str] = {pkg.lower() for s in NOISE.values() for pkg in s}

# clean_pkg can emit canonical Java subjects (Redis, Kafka, ...). They are
# ordinary NORM entries, so lookup needs no Spring-specific branch.
_JAVA_SUBJECT_NORM = {name: name for name in sorted(SPRING_SUBJECT_NAMES)}

NORM = {
    "java": {**_JAVA_SUBJECT_NORM, **NORM_JAVA},
    "py": NORM_PY,
    "ts": NORM_TS,
    "actions": NORM_ACTIONS,
    "kotlin": {**_JAVA_SUBJECT_NORM, **NORM_KOTLIN},
    "go": NORM_GO,
    "rust": NORM_RUST,
    "ruby": NORM_RUBY,
}



TARGETS = [
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "go.mod",
    "Cargo.toml",
    "Gemfile",
    "Dockerfile",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yaml",
]


HOSTING_BLOCKLIST = {
    "github.com", "gitlab.com", "bitbucket.org",
    "npmjs.com", "npmjs.org", "pypi.org", "pypi.python.org",
    "crates.io", "maven.org", "apache.org", "rubygems.org", "proxy.golang.org",
    "readthedocs.io", "readthedocs.org", "rtfd.io", "github.io", "gitbook.io", "pages.dev", "vercel.app",
    "youtube.com", "youtu.be",
    # Go/Rust registry and documentation hosts. Their favicons are language
    # logos, not package logos.
    "docs.rs", "pkg.go.dev", "go.dev", "golang.org", "godoc.org", "gopkg.in",
    "google.golang.org", "rust-lang.org", "lib.rs",
}


def is_generic_host(domain: str) -> bool:
    """True for registry/docs/hosting hosts that only expose generic logos."""
    host = (domain or "").strip().lower().split(":", 1)[0].removeprefix("www.")
    return host in HOSTING_BLOCKLIST or host.endswith(".github.io")



_MAVEN_REGISTRY_URL = "https://search.maven.org/solrsearch/select?q={pkg}&rows=1&wt=json"

PACKAGE_REGISTRY = {
    "ts": "https://registry.npmjs.org/{pkg}",
    "py": "https://pypi.org/pypi/{pkg}/json",
    "java": _MAVEN_REGISTRY_URL,
    "kotlin": _MAVEN_REGISTRY_URL,
    "rust": "https://crates.io/api/v1/crates/{pkg}",
    "ruby": "https://rubygems.org/api/v1/gems/{pkg}.json",
}
