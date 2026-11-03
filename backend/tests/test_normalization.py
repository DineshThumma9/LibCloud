from app.constants import SLUG_MAP
from app.parser import DependencyParser


class TestCacheKeyConsistency:
    def test_cache_keys_match(self):
        for tech in ["GitHub Actions", "PostgreSQL", "ChromaDB", "Pinecone"]:
            slug = SLUG_MAP.get(tech, tech).lower()
            assert slug.islower()
            assert not slug.startswith(" ")


class TestConstantsFixes:
    def test_slug_map_brand_corrections(self):
        assert SLUG_MAP["OkHttp"] == "square"
        assert SLUG_MAP["Google Gemini"] == "googlegemini"
        assert SLUG_MAP["Radix UI"] == "radixui"
        assert SLUG_MAP["Werkzeug"].endswith("werkzeug-icon.svg")
        assert SLUG_MAP["Node.js"] == "nodedotjs"
        assert SLUG_MAP["HeroUI"] == "heroui"
        assert "Tabler Icons" not in SLUG_MAP
        assert "Nomic Foundation" not in SLUG_MAP

    def test_go_subpackage_noise_filtering(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("github.com/stretchr/testify/assert", "go.mod")
        assert res is None and lang is None

        res, lang = parser.normalize_pkg("github.com/stretchr/testify/require", "go.mod")
        assert res is None and lang is None

    def test_next_themes_normalization(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("next-themes", "package.json")
        assert res == "Next.js"
        assert lang == "ts"

    def test_neondatabase_normalization(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("@neondatabase/serverless", "package.json")
        assert res == "PostgreSQL"
        assert lang == "ts"

    def test_elasticsearch_java_normalization(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("co.elastic.clients:elasticsearch-java", "pom.xml")
        assert res == "Elasticsearch"
        assert lang == "java"

    def test_neo4j_casing_consistency(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("langchain-neo4j", "pyproject.toml")
        assert res == "Neo4j"
        assert lang == "py"

    def test_kotlin_jpa_consistency(self):
        parser = DependencyParser()
        res, lang = parser.normalize_pkg("spring-boot-starter-data-jpa", "build.gradle.kts")
        assert res == "JPA / Hibernate"
        assert lang == "kotlin"


class TestTechnologyNormalization:
    def test_new_technology_normalizations(self):
        parser = DependencyParser()

        cases = [
            ("langchain-checkpoint-postgres", "pyproject.toml", "PostgreSQL", "py"),
            ("langchain-redis", "pyproject.toml", "Redis", "py"),
            ("langchain-mcp-adapters", "pyproject.toml", "MCP", "py"),
            ("mcp-server-qdrant", "pyproject.toml", "Qdrant", "py"),
            ("mcp", "pyproject.toml", "FastMCP", "py"),
            ("sse-starlette", "pyproject.toml", "Starlette", "py"),
            ("uvloop", "pyproject.toml", "libuv", "py"),
            ("python-jose", "pyproject.toml", "JWT", "py"),
            ("beautifulsoup4", "pyproject.toml", "Beautiful Soup", "py"),
            ("sockjs-client", "package.json", "SockJS", "ts"),
            ("astryxdesign", "package.json", "Astryx", "ts"),
            ("reportlab", "requirements.txt", "ReportLab", "py"),
            ("tf_keras", "requirements.txt", "Keras", "py"),
            ("tf-keras", "requirements.txt", "Keras", "py"),
            ("urllib3", "requirements.txt", "urllib3", "py"),
            ("@uiw/react-codemirror", "package.json", "CodeMirror", "ts"),
            ("jspdf-autotable", "package.json", "jsPDF", "ts"),
            ("jspdf", "package.json", "jsPDF", "ts"),
            ("postcss", "package.json", "PostCSS", "ts"),
            ("oxlint", "package.json", "Oxlint", "ts"),
            ("djangorestframework", "requirements.txt", "Django", "py"),
            ("pyjwt", "requirements.txt", "JWT", "py"),
            ("moviepy", "requirements.txt", "MoviePy", "py"),
            ("react-native-safe-area-context", "package.json", "React Native", "ts"),
            ("react-native-screens", "package.json", "React Native", "ts"),
            ("react-native-svg", "package.json", "React Native", "ts"),
            ("react-native-web", "package.json", "React Native", "ts"),
            ("eslint-plugin-react", "package.json", "ESLint", "ts"),
            ("eslint-plugin-turbo", "package.json", "ESLint", "ts"),
            ("softprops/action-gh-release", ".github/workflows/deploy.yml", "GitHub Actions", "actions"),
            ("golangci/golangci-lint-action", ".github/workflows/lint.yml", "GitHub Actions", "actions"),
            ("volley", "pom.xml", "Android", "java"),
            ("android-sdk", "pom.xml", "Android", "java"),
            ("solana-sdk", "Cargo.toml", "Solana", "rust"),
            ("solana-program", "Cargo.toml", "Solana", "rust"),
            ("solana-client", "Cargo.toml", "Solana", "rust"),
            ("solana-rpc-client", "Cargo.toml", "Solana", "rust"),
            ("@solana/web3.js", "package.json", "Solana", "ts"),
            ("@solana/spl-token", "package.json", "Solana", "ts"),
            ("@solana-developers/helpers", "package.json", "Solana", "ts"),
            ("eslint-plugin-jsx-a11y", "package.json", "ESLint", "ts"),
            ("react-native-gesture-handler", "package.json", "React Native", "ts"),
            ("ts-mocha", "package.json", "Mocha", "ts"),
            ("hardhat-gas-reporter", "package.json", "Hardhat", "ts"),
            ("vite-plugin-node-polyfills", "package.json", "Vite", "ts"),
            ("react-lottie", "package.json", "Lottie", "ts"),
            ("connect-mongo", "package.json", "MongoDB", "ts"),
            ("multer-storage-cloudinary", "package.json", "Cloudinary", "ts"),
            ("react-spotify-embed", "package.json", "Spotify", "ts"),
            ("react-github-calendar", "package.json", "GitHub", "ts"),
            ("redux-persist", "package.json", "Redux", "ts"),
            ("next-pwa", "package.json", "Next.js", "ts"),
            ("bcrypt-ts", "package.json", "Bcrypt", "ts"),
            ("serde-wasm-bindgen", "Cargo.toml", "Serde", "rust"),
            ("connect-flash", "package.json", "Express", "ts"),
            ("cookieparser", "package.json", "Express", "ts"),
            ("ejs-mate", "package.json", "Express", "ts"),
            ("request-ip", "package.json", "Express", "ts"),
            ("passport-local-mongoose", "package.json", "MongoDB", "ts"),
            ("react-confetti", "package.json", "React", "ts"),
            ("react-cool-inview", "package.json", "React", "ts"),
            ("use-sound", "package.json", "React", "ts"),
            ("react-chartjs-2", "package.json", "Chart.js", "ts"),
            ("werkzeug", "requirements.txt", "Werkzeug", "py"),
            ("multer", "package.json", "Express", "ts"),
            ("method-override", "package.json", "Express", "ts"),
            ("fs", "package.json", "Node.js", "ts"),
            ("expo-constants", "package.json", "Expo", "ts"),
            ("@nextui-org/react", "package.json", "HeroUI", "ts"),
            ("@nomiclabs/hardhat-ethers", "package.json", "hardhat-ethers", "ts"),
            ("@nomicfoundation/hardhat-ethers", "package.json", "nomiclabs", "ts"),
            ("@tabler/icons-react", "package.json", "Tabler Icons", "ts"),
            ("appleboy/ssh-action@v1.0.3", ".github/workflows/ci.yml", "GitHub Actions", "actions"),
            ("pygithub", "requirements.txt", "GitHub", "py"),
            ("PyGithub", "pyproject.toml", "GitHub", "py"),
            # Polyglot cleaners keep the owner/group/scope for normalization.
            ("github.com/jackc/pgx/v5", "go.mod", "PostgreSQL", "go"),
            ("github.com/gorilla/csrf", "go.mod", "Gorilla", "go"),
            ("androidx.compose.material3:material3", "build.gradle.kts", "Material Design", "kotlin"),
            ("io.ktor:ktor-client", "build.gradle.kts", "Ktor", "kotlin"),
            ("@resvg/resvg-js", "package.json", "Resvg", "ts"),
            ("@heroicons/react", "package.json", "Heroicons", "ts"),
            ("@alloc/quick-lru", "package.json", "quick-lru", "ts"),
            ("@jridgewell/resolve-uri", "package.json", "resolve-uri", "ts"),
            ("tauri-plugin-sql", "Cargo.toml", "Tauri", "rust"),
        ]

        for raw, fname, expected_norm, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected_norm, f"Expected {raw} -> {expected_norm}, got {norm}"
            assert lang == expected_lang

    def test_noise_filtering(self):
        parser = DependencyParser()
        noise_samples = [
            ("cors", "package.json"),
            ("cros", "package.json"),
            ("bun-plugin-tailwind", "package.json"),
            ("husky", "package.json"),
            ("cors", "requirements.txt"),
            ("install", "package.json"),
            ("glob", "package.json"),
            ("tls", "package.json"),
            ("db", "package.json"),
            ("simple_asn1", "Cargo.toml"),
            ("zkpdf-lib", "Cargo.toml"),
            ("github.com/peterh/liner", "go.mod"),
            ("github.com/mattn/go-runewidth", "go.mod"),
            ("github.com/dustin/go-humanize", "go.mod"),
            ("github.com/google/uuid", "go.mod"),
            ("github.com/kballard/go-shellquote", "go.mod"),
            ("github.com/google/pprof", "go.mod"),
            ("google.golang.org/genproto", "go.mod"),
            ("google.golang.org/genproto/googleapis/api", "go.mod"),
            ("gopkg.in/yaml.v3", "go.mod"),
            ("golang.org/x/exp", "go.mod"),
            ("golang.org/x/mod", "go.mod"),
            ("modernc.org/libc", "go.mod"),
            ("github.com/klauspost/compress", "go.mod"),
            ("github.com/hashicorp/go-hclog", "go.mod"),
            ("anyhow", "Cargo.toml"),
            ("rand", "Cargo.toml"),
            ("rayon", "Cargo.toml"),
            ("chrono", "Cargo.toml"),
            ("regex-automata", "Cargo.toml"),
            ("tokio-util", "Cargo.toml"),
            ("hyper-util", "Cargo.toml"),
            ("clap_derive", "Cargo.toml"),
            ("serde_derive", "Cargo.toml"),
            ("sqlx-core", "Cargo.toml"),
            ("diesel_derives", "Cargo.toml"),
            ("github.com/hashicorp/go-hclog", "go.mod"),
            ("libc", "Cargo.toml"),
            ("futures", "Cargo.toml"),
            ("uuid", "Cargo.toml"),
            ("tempfile", "Cargo.toml"),
            ("winnow", "Cargo.toml"),
            ("yansi", "Cargo.toml"),
            ("toml", "Cargo.toml"),
            ("globset", "Cargo.toml"),
            ("thiserror", "Cargo.toml"),
            ("androidx.navigation:navigation-fragment-ktx", "build.gradle.kts"),
            ("com.google.guava:guava", "pom.xml"),
            ("commons-io:commons-io", "pom.xml"),
            ("json", "Gemfile"),
            ("faker", "Gemfile"),
            ("simplecov", "Gemfile"),
            ("watchdog", "requirements.txt"),
            ("pynacl", "requirements.txt"),
            ("PyNaCl", "pyproject.toml"),
            ("bufferutil", "package.json"),
            ("utf-8-validate", "package.json"),
            ("ws", "package.json"),
            ("stream", "package.json"),
            ("supports-color", "package.json"),
            ("@swc-node/register", "package.json"),
            ("express-http-proxy", "package.json"),
            ("metro-react-native-babel-preset", "package.json"),
            ("@pmmmwh/react-refresh-webpack-plugin", "package.json"),
            ("jest-util", "package.json"),
            ("jest-environment-node", "package.json"),
            ("hiredis", "requirements.txt"),
            ("more-itertools", "pyproject.toml"),
            ("androidx.core:core-ktx", "build.gradle.kts"),
            ("androidx.appcompat:appcompat", "build.gradle"),
            ("androidx.constraintlayout:constraintlayout", "build.gradle.kts"),
            ("car-ui-lib", "build.gradle"),
            ("org.apache.poi:poi-ooxml", "pom.xml"),
            ("reflect-metadata", "package.json"),
            ("source-map-support", "package.json"),
            ("better-sqlite3", "package.json"),
            ("@repo/typescript-config", "package.json"),
            ("aiofiles", "requirements.txt"),
            ("pathspec", "requirements.txt"),
            ("rank-bm25", "requirements.txt"),
            ("com.itextpdf:io", "pom.xml"),
            ("com.itextpdf:kernel", "pom.xml"),
            ("com.fasterxml.jackson.datatype:jackson-datatype-jsr310", "pom.xml"),
            ("androidx.core:core-splashscreen", "build.gradle.kts"),
        ]
        for raw, fname in noise_samples:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm is None, f"Expected {raw} in {fname} to be filtered as noise, got {norm}"

    def test_noise_keeps_branded_packages(self):
        parser = DependencyParser()
        cases = [
            ("serde_json", "Cargo.toml", "Serde", "rust"),
            ("tokio", "Cargo.toml", "Tokio", "rust"),
            ("clap", "Cargo.toml", "Clap", "rust"),
            ("axum", "Cargo.toml", "Axum", "rust"),
            ("diesel", "Cargo.toml", "Diesel", "rust"),
            ("rusqlite", "Cargo.toml", "SQLite", "rust"),
            ("tauri-plugin-sql", "Cargo.toml", "Tauri", "rust"),
            ("go.uber.org/zap", "go.mod", "Zap", "go"),
            ("github.com/sirupsen/logrus", "go.mod", "Logrus", "go"),
            ("github.com/rs/zerolog", "go.mod", "Zerolog", "go"),
            ("github.com/gin-gonic/gin", "go.mod", "Gin", "go"),
            ("github.com/spf13/cobra", "go.mod", "Cobra", "go"),
            ("github.com/alecthomas/kong", "go.mod", "Kong", "go"),
            ("modernc.org/sqlite", "go.mod", "SQLite", "go"),
            ("github.com/mattn/go-sqlite3", "go.mod", "SQLite", "go"),
            ("github.com/jackc/pgx/v5", "go.mod", "PostgreSQL", "go"),
            ("github.com/go-sql-driver/mysql", "go.mod", "MySQL", "go"),
            ("modernc.org/cc", "go.mod", "ModernC", "go"),
            ("modernc.org/opt", "go.mod", "ModernC", "go"),
            ("github.com/go-openapi/analysis", "go.mod", "OpenAPI", "go"),
            ("google.golang.org/protobuf/proto", "go.mod", "Protocol Buffers", "go"),
            ("google.golang.org/grpc", "go.mod", "gRPC", "go"),
            ("io.ktor:ktor-client", "build.gradle.kts", "Ktor", "kotlin"),
            ("org.jetbrains.kotlinx:kotlinx-coroutines-test", "build.gradle.kts", "Kotlin", "kotlin"),
            ("org.junit.jupiter:junit-jupiter", "pom.xml", "JUnit", "java"),
            ("rails", "Gemfile", "Ruby on Rails", "ruby"),
            ("rspec", "Gemfile", "RSpec", "ruby"),
        ]
        for raw, fname, expected_norm, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected_norm, f"Expected {raw} -> {expected_norm}, got {norm}"
            assert lang == expected_lang

    def test_noise_does_not_leak_between_languages(self):
        from app.services.icons import _is_noise

        assert _is_noise("yaml", "pyyaml", "py") is False
        assert _is_noise("json", "requests", "py") is False
        assert _is_noise("yaml", "yaml.v3", "go") is True
        assert _is_noise("json", "json", "go") is True
        assert _is_noise("Serde", "serde", "rust") is False
