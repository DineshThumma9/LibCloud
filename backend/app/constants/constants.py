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
    "function", "task", "contract", "verifier", "bom", "dependencies",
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
    "thymeleaf": "Thymeleaf",
}

# Canonical names clean_pkg can produce; registered as Java/Kotlin NORM entries.
SPRING_SUBJECT_NAMES = frozenset(_SPRING_SUBJECTS.values())


# Suffix patterns per language
LANG_SUFFIX_PATTERNS = {
    "py": re.compile(r"[-_](?:client|sdk|driver|connector|python|py|py3|headless|contrib|binary|bindings)$", re.IGNORECASE),
    "ruby": re.compile(r"[-_](?:client|sdk|driver|connector|ruby|rb)$", re.IGNORECASE),
    "rust": re.compile(r"[-_](?:client|sdk|driver|connector|rs)$", re.IGNORECASE),
    "java": re.compile(r"[-_](?:client|sdk|driver|connector|java|j)$", re.IGNORECASE),
    "kotlin": re.compile(r"[-_](?:client|sdk|driver|connector|java|j|kt)$", re.IGNORECASE),
    "ts": re.compile(r"[-_](?:client|sdk|driver|connector|nodejs|node)$", re.IGNORECASE),
    "go": re.compile(r"[-_](?:client|sdk|driver|connector|go)$", re.IGNORECASE),
}

# Prefix patterns per language
LANG_PREFIX_PATTERNS = {
    "py": re.compile(r"^(?:python[-_]|py[-_]|py3[-_])", re.IGNORECASE),
    "ruby": re.compile(r"^ruby[-_]", re.IGNORECASE),
    "go": re.compile(r"^go[-_]", re.IGNORECASE),
    "java": re.compile(r"^java[-_]", re.IGNORECASE),
    "kotlin": re.compile(r"^(?:kotlin|java)[-_]", re.IGNORECASE),
}


def clean_stem(stem: str, lang: str) -> str:
    """Iteratively strip common suffixes and language prefixes while preserving stem length >= 3."""
    clean = stem.strip()
    suffix_pat = LANG_SUFFIX_PATTERNS.get(lang)
    if suffix_pat:
        while True:
            subbed = suffix_pat.sub("", clean)
            if subbed != clean and len(subbed) >= 3:
                clean = subbed
            else:
                break
    prefix_pat = LANG_PREFIX_PATTERNS.get(lang)
    if prefix_pat:
        subbed = prefix_pat.sub("", clean)
        if len(subbed) >= 3:
            clean = subbed
    return clean


def _split_colon(x: str, lang: str = "java") -> str:
    raw = x.strip()
    if ":" in raw:
        group_id, artifact = raw.split(":", 1)
        group_id = group_id.strip()
        artifact = artifact.strip()
    else:
        group_id, artifact = "", raw

    for prefix in _SPRING_PREFIXES:
        if not artifact.startswith(prefix):
            continue

        remainder = artifact[len(prefix):]
        if not remainder:
            if prefix.startswith("spring-boot"):
                return "Spring Boot"
            if prefix.startswith("spring-"):
                return "Spring"
            return artifact

        tokens = [t for t in remainder.split("-") if t]
        subject = "-".join(t for t in tokens if t not in _SPRING_ROLE_TOKENS)
        if subject in _SPRING_SUBJECTS:
            return _SPRING_SUBJECTS[subject]
        if not subject and (group_id.startswith("org.springframework") or prefix.startswith("spring-")):
            return "Spring Boot" if prefix.startswith("spring-boot") else "Spring"
        return subject or remainder

    return clean_stem(artifact, lang)

_strip = lambda x: x.strip()


def _ts_pkg(x: str) -> str:
    # Keep the scope in the cleaned/grouping key. Unknown scopes must not
    # collapse onto generic leaves such as `core`, `cli`, or `sdk`.
    clean = x.strip()
    if clean.startswith("@") and "/" in clean:
        scope, leaf = clean.split("/", 1)
        cleaned_leaf = clean_stem(leaf, "ts")
        return f"{scope}/{cleaned_leaf}" if len(cleaned_leaf) >= 3 else clean
    return clean_stem(clean, "ts")


def _go_pkg(x: str) -> str:
    name = re.sub(r"/v[0-9]+$", "", x.strip())
    parts = [p for p in name.split("/") if p]
    if len(parts) >= 3 and "." in parts[0]:
        leaf = parts[2]
    else:
        leaf = parts[-1] if parts else name
    return clean_stem(leaf, "go")


def _actions_pkg(x: str) -> str:
    return re.sub(r"/\.github/workflows/.*$", "", x.split("@")[0].strip())


clean_pkg = {
    "ts": _ts_pkg,
    "java": _split_colon,
    "kotlin": lambda x: _split_colon(x, "kotlin"),
    "actions": _actions_pkg,
    "py": lambda x: clean_stem(re.sub(r'\[.*\]', '', x).strip(), "py"),
    "go": _go_pkg,
    "rust": lambda x: clean_stem(x.strip(), "rust"),
    "ruby": lambda x: clean_stem(x.strip(), "ruby"),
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
    (re.compile(r"^software\.amazon\.awscdk($|[:.])"), "AWS CDK"),
    (re.compile(r"^aws-cdk($|[-_.])"), "AWS CDK"),
    (re.compile(r"^org\.thymeleaf($|[:.])"), "Thymeleaf"),
    (re.compile(r"^thymeleaf(?:$|[-_])"), "Thymeleaf"),
    (re.compile(r"^io\.jsonwebtoken($|:)"), "JWT"),
    (re.compile(r"^org\.springframework:spring-(?:context|tx|jdbc|aop|beans|orm|web|webmvc|webflux|core|expression|aspects|instrument|messaging|oxm|websocket)$"), "Spring"),
    (re.compile(r"^org\.hibernate(?:\.orm)?:hibernate-(?:core|entitymanager)$"), "JPA / Hibernate"),
    (re.compile(r"^org\.jooq(?:\.pro)?:jooq$"), "jOOQ"),
]

_TREE_SITTER_PATTERN = (re.compile(r"^(?:web[-_])?tree[-_]sitter($|[-_])"), "Tree-sitter")
_TIKTOKEN_PATTERN = (re.compile(r"^(?:@[^/]+/)?(?:.*[-_])?tiktoken($|[-_])"), "Tiktoken")
_AST_GREP_PATTERN = (re.compile(r"^ast[-_]grep($|[-_])"), "ast-grep")
_AUTOMERGE_PATTERN = (re.compile(r"^(?:@automerge/|automerge(?:$|[-_]))"), "Automerge")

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
        (re.compile(r"^prettier-plugin-"), "Prettier"),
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
        (re.compile(r"^@opentelemetry/"), "OpenTelemetry"),
        (re.compile(r"^opentelemetry($|[-_])"), "OpenTelemetry"),
        (re.compile(r"^@fontsource(?:-variable)?/"), "Fontsource"),
        (re.compile(r"^fontsource($|[-_])"), "Fontsource"),
        (re.compile(r"^@aws-cdk/"), "AWS CDK"),
        (re.compile(r"^aws-cdk($|[-_])"), "AWS CDK"),
        (re.compile(r"^@aws-sdk/"), "AWS SDK"),
        (re.compile(r"^@img/"), "Sharp"),
        (re.compile(r"^sharp($|[-_])"), "Sharp"),
        (re.compile(r"^imagemin($|[-_])"), "Imagemin"),
        (re.compile(r"^gatsby($|[-_])"), "Gatsby"),
        _TREE_SITTER_PATTERN,
        _TIKTOKEN_PATTERN,
        (re.compile(r"^@ast-grep/"), "ast-grep"),
        _AST_GREP_PATTERN,
        (re.compile(r"^ag-charts($|-)"), "AG Charts"),
        (re.compile(r"^@locator/"), "LocatorJS"),
        _AUTOMERGE_PATTERN,
        (re.compile(r"^@xterm/"), "Xterm.js"),
        (re.compile(r"^@vueuse/"), "VueUse"),
        (re.compile(r"^@unocss/"), "UnoCSS"),
        (re.compile(r"^@sqlite\.org/sqlite-wasm$"), "SQLite"),
        (re.compile(r"^(?:vue-i18n$|@intlify/)"), "Vue I18n"),
        (re.compile(r"^lodash\."), "Lodash"),
        (re.compile(r"^@(?:material-ui|base-ui)/"), "Material UI"),
        (re.compile(r"^livekit(?:$|-)"), "LiveKit"),
        (re.compile(r"-webpack-plugin$"), "Webpack"),
        (re.compile(r"^(?:vue-loader|vue-style-loader)$"), "Vue.js"),
        (re.compile(r"^(?:sass|sass-loader)$"), "Sass"),
    ],
    "rust": [
        (re.compile(r"^opentelemetry($|[-_])"), "OpenTelemetry"),
        (re.compile(r"^solana($|[-_])"), "Solana"),
        (re.compile(r"^spl[-_]"), "Solana"),
        (re.compile(r"^solana[-_]"), "Solana"),
        (re.compile(r"^anchor[-_]"), "Anchor"),
        (re.compile(r"^tokio[-_]"), "Tokio"),
        (re.compile(r"^actix[-_]"), "Actix"),
        (re.compile(r"^tauri[-_]"), "Tauri"),
        (re.compile(r"^serde[-_]?"), "Serde"),
        (re.compile(r"^(?:wasm-bindgen(?:$|[-_])|web-sys$|js-sys$)"), "WebAssembly"),
        _TREE_SITTER_PATTERN,
        _TIKTOKEN_PATTERN,
        _AST_GREP_PATTERN,
        _AUTOMERGE_PATTERN,
    ],
    "py": [
        (re.compile(r"^aws[-_]cdk($|[-_.])"), "AWS CDK"),
        (re.compile(r"^opentelemetry($|[-_])"), "OpenTelemetry"),
        (re.compile(r"^requests-"), "Requests"),
        (re.compile(r"^firebase($|-)"), "Firebase"),
        (re.compile(r"^django($|-)"), "Django"),
        (re.compile(r"^pytest($|[-_])"), "Pytest"),
        _TREE_SITTER_PATTERN,
        _TIKTOKEN_PATTERN,
        _AST_GREP_PATTERN,
        (re.compile(r"^graphql(?:$|[-_])"), "GraphQL"),
        (re.compile(r"^graphene(?:$|[-_])"), "GraphQL"),
        (re.compile(r"^livekit(?:$|[-_])"), "LiveKit"),
    ],
    "ruby": [
        (re.compile(r"^opentelemetry($|[-_])"), "OpenTelemetry"),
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
        (re.compile(r"^github\.com/modelcontextprotocol/"), "MCP"),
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

_TEST_SUPPORT_RE = re.compile(r"[-_]test[-_]support$")

NOISE_PATTERNS: dict[str, list[re.Pattern]] = {
    "py": [
        re.compile(r"^types[-_]"),
        re.compile(r"[-_]stubs$"),
        _TEST_SUPPORT_RE,
    ],
    "rust": [_TEST_SUPPORT_RE],
    "ts": [_TEST_SUPPORT_RE],
}

ALL_NOISE: set[str] = {pkg.lower() for s in NOISE.values() for pkg in s}


def is_noise_pkg(norm_name: str, slug: str, dep_origin: str = "") -> bool:
    """Return True if norm_name or slug is noise for dep_origin's ecosystem."""
    noise = NOISE.get(dep_origin, ALL_NOISE) if dep_origin else ALL_NOISE
    return norm_name.lower() in noise or slug in noise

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
    "npmjs.com", "npmjs.org", "npm.im", "pypi.org", "pypi.python.org",
    "crates.io", "maven.org", "apache.org", "rubygems.org", "proxy.golang.org",
    "readthedocs.io", "readthedocs.org", "rtfd.io", "github.io", "gitbook.io", "pages.dev", "vercel.app",
    "deepwiki.com", "youtube.com", "youtu.be",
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
