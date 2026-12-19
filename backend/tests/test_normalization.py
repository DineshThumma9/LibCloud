from app.constants import SLUG_MAP
from app.parsers import DependencyParser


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
            ("mcp", "pyproject.toml", "MCP", "py"),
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
            ("@nomiclabs/hardhat-ethers", "package.json", "Hardhat", "ts"),
            ("@nomicfoundation/hardhat-ethers", "package.json", "Hardhat", "ts"),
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
            ("@alloc/quick-lru", "package.json", "@alloc/quick-lru", "ts"),
            ("@jridgewell/resolve-uri", "package.json", "@jridgewell/resolve-uri", "ts"),
            ("tauri-plugin-sql", "Cargo.toml", "Tauri", "rust"),
            # OpenTelemetry & Fontsource polyglot regex normalization
            ("@opentelemetry/api", "package.json", "OpenTelemetry", "ts"),
            ("@opentelemetry/sdk-node", "package.json", "OpenTelemetry", "ts"),
            ("opentelemetry-instrumentation-express", "package.json", "OpenTelemetry", "ts"),
            ("@fontsource/inter", "package.json", "Fontsource", "ts"),
            ("@fontsource-variable/geist", "package.json", "Fontsource", "ts"),
            ("fontsource-poppins", "package.json", "Fontsource", "ts"),
            ("opentelemetry-api", "requirements.txt", "OpenTelemetry", "py"),
            ("opentelemetry-instrumentation-fastapi", "requirements.txt", "OpenTelemetry", "py"),
            ("opentelemetry-api", "Gemfile", "OpenTelemetry", "ruby"),
            ("opentelemetry", "Cargo.toml", "OpenTelemetry", "rust"),
            ("opentelemetry-otlp", "Cargo.toml", "OpenTelemetry", "rust"),
            # AWS CDK & AWS SDK polyglot regex normalization
            ("@aws-cdk/core", "package.json", "AWS CDK", "ts"),
            ("@aws-cdk/aws-s3", "package.json", "AWS CDK", "ts"),
            ("@aws-cdk/asset-awscli-v1", "package.json", "AWS CDK", "ts"),
            ("aws-cdk", "package.json", "AWS CDK", "ts"),
            ("aws-cdk-lib", "package.json", "AWS CDK", "ts"),
            ("@aws-sdk/client-s3", "package.json", "AWS SDK", "ts"),
            ("aws-cdk.core", "requirements.txt", "AWS CDK", "py"),
            ("aws_cdk.aws_s3", "requirements.txt", "AWS CDK", "py"),
            ("aws_cdk_lib", "requirements.txt", "AWS CDK", "py"),
            ("software.amazon.awscdk:core", "pom.xml", "AWS CDK", "java"),
            ("software.amazon.awscdk:aws-s3", "build.gradle.kts", "AWS CDK", "kotlin"),
            # @img & sharp & image packages
            ("@img/sharp-darwin-arm64", "package.json", "Sharp", "ts"),
            ("@img/sharp-libvips-linux-x64", "package.json", "Sharp", "ts"),
            ("@img/colour", "package.json", "Sharp", "ts"),
            ("sharp", "package.json", "Sharp", "ts"),
            ("sharp-win32-x64", "package.json", "Sharp", "ts"),
            ("imagemin-pngquant", "package.json", "Imagemin", "ts"),
            ("gatsby-plugin-image", "package.json", "Gatsby", "ts"),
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


class TestSpringBootNormalization:
    def test_spring_boot_subjects(self):
        parser = DependencyParser()
        cases = [
            ("spring-boot-starter-data-redis", "pom.xml", "Redis", "java"),
            ("org.springframework.boot:spring-boot-starter-data-redis", "pom.xml", "Redis", "java"),
            ("spring-boot-starter-data-redis-reactive", "build.gradle.kts", "Redis", "kotlin"),
            ("spring-boot-starter-data-mongodb", "pom.xml", "MongoDB", "java"),
            ("spring-boot-starter-data-mongodb-reactive", "build.gradle.kts", "MongoDB", "kotlin"),
            ("spring-boot-starter-data-neo4j", "pom.xml", "Neo4j", "java"),
            ("spring-boot-starter-data-elasticsearch", "pom.xml", "Elasticsearch", "java"),
            ("spring-boot-starter-data-cassandra", "pom.xml", "Apache Cassandra", "java"),
            ("spring-boot-starter-data-couchbase", "pom.xml", "Couchbase", "java"),
            ("spring-boot-starter-data-solr", "pom.xml", "Solr", "java"),
            ("spring-boot-starter-data-jpa", "pom.xml", "JPA / Hibernate", "java"),
            ("spring-boot-starter-data-jpa", "build.gradle.kts", "JPA / Hibernate", "kotlin"),
            ("spring-boot-starter-session-data-redis", "pom.xml", "Redis", "java"),
            ("spring-session-data-redis", "pom.xml", "Redis", "java"),
            ("spring-session-data-mongodb", "pom.xml", "MongoDB", "java"),
            ("spring-boot-starter-kafka", "pom.xml", "Apache Kafka", "java"),
            ("spring-boot-starter-flyway", "pom.xml", "Flyway", "java"),
            ("spring-boot-docker-compose", "pom.xml", "Docker", "java"),
            ("spring-cloud-starter-stream-kafka", "pom.xml", "Apache Kafka", "java"),
            ("spring-cloud-starter-stream-rabbit", "pom.xml", "RabbitMQ", "java"),
            ("spring-cloud-starter-bus-amqp", "pom.xml", "RabbitMQ", "java"),
            ("spring-cloud-starter-consul-discovery", "pom.xml", "Consul", "java"),
            ("spring-cloud-starter-vault-config", "pom.xml", "Vault", "java"),
            ("spring-cloud-starter-kubernetes-client", "pom.xml", "Kubernetes", "java"),
            ("spring-ai-starter-model-openai", "pom.xml", "OpenAI", "java"),
            ("spring-ai-openai", "pom.xml", "OpenAI", "java"),
            ("spring-ai-starter-model-anthropic", "pom.xml", "Anthropic", "java"),
            ("spring-boot-starter-security", "pom.xml", "Spring Security", "java"),
            ("spring-boot-starter-oauth2-client", "pom.xml", "OAuth2", "java"),
            ("spring-boot-starter-oauth2-resource-server", "pom.xml", "OAuth2", "java"),
            ("spring-boot-starter-amqp", "pom.xml", "RabbitMQ", "java"),
            ("spring-boot-starter-graphql", "pom.xml", "GraphQL", "java"),
        ]

        for raw, fname, expected_norm, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected_norm, f"Expected {raw} -> {expected_norm}, got {norm}"
            assert lang == expected_lang

    def test_unknown_spring_subject_does_not_fall_back(self):
        parser = DependencyParser()
        cases = [
            ("spring-boot-starter-data-unknown", "unknown"),
            ("spring-cloud-starter-gateway", "gateway"),
            ("spring-cloud-starter-gateway-server-webflux", "gateway"),
            ("spring-cloud-starter-circuitbreaker-reactor-resilience4j", "resilience4j"),
        ]

        for raw, expected_clean in cases:
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm == expected_clean
            assert norm != "Spring Boot"
            assert lang == "java"

        cleaned = {row["cleaned_name"] for row in parser.unnormalized_rows()}
        assert cleaned == {expected for _, expected in cases}

        for raw, expected_group in (
            ("spring-boot-starter-web", "Spring Boot"),
            ("spring-boot-starter", "Spring Boot"),
            ("spring-cloud-dependencies", "Spring"),
        ):
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm == expected_group
            assert lang == "java"

    def test_java_test_artifacts_are_filtered(self):
        parser = DependencyParser()
        cases = [
            "org.springframework.boot:spring-boot-starter-test",
            "org.springframework.boot:spring-boot-starter-webmvc-test",
            "org.springframework.boot:spring-boot-starter-kafka-test",
            "org.springframework.kafka:spring-kafka-test",
            "org.jetbrains.kotlinx:kotlinx-coroutines-test",
        ]

        for raw in cases:
            norm, lang = parser.normalize_pkg(
                raw, "build.gradle.kts" if raw.endswith("coroutines-test") else "pom.xml"
            )
            assert norm is None and lang is None

        reasons = {row["raw_name"]: row["reason"] for row in parser.can_records}
        assert reasons[cases[0]] == "noise_blocklist"
        assert reasons[cases[1]] == "test_suffix"
        assert reasons[cases[2]] == "test_suffix"
        assert reasons[cases[3]] == "test_suffix"
        assert reasons[cases[4]] == "test_suffix"

        norm, lang = parser.normalize_pkg("org.apache.maven.plugins:maven-checkstyle-maven-plugin", "pom.xml")
        assert norm is None and lang is None
        assert parser.can_records[-1]["reason"] == "maven_build_plumbing"

    def test_java_noise_matches_full_maven_coordinates(self):
        parser = DependencyParser()
        for raw in (
            "org.springframework.boot:spring-boot-devtools",
            "org.springframework.security:spring-security-test",
        ):
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm is None and lang is None

    def test_non_spring_package_is_not_subject_extracted(self):
        parser = DependencyParser()
        norm, lang = parser.normalize_pkg("com.example:data-redis", "pom.xml")
        assert norm == "data-redis"
        assert lang == "java"

    def test_non_boot_spring_packages_unchanged(self):
        parser = DependencyParser()
        cases = [
            ("spring-kafka", "Apache Kafka"),
            ("spring-security-oauth2-jose", "OAuth2"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm == expected
            assert lang == "java"

    def test_spring_boot_noise_unchanged(self):
        parser = DependencyParser()
        for raw in (
            "spring-boot-starter-test",
            "spring-boot-devtools",
            "org.springframework.boot:spring-boot-starter-test",
            "org.springframework.boot:spring-boot-devtools",
        ):
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm is None and lang is None


class TestLanguagePacks:
    def test_packs_cover_all_languages(self):
        from app.constants import NORM, clean_pkg
        from app.normalization import LANG_PACKS

        assert set(LANG_PACKS) == set(NORM) == set(clean_pkg)

    def test_java_and_kotlin_share_one_pack(self):
        from app.normalization import LANG_PACKS

        assert LANG_PACKS["java"] is LANG_PACKS["kotlin"]

    def test_java_subject_is_a_normal_candidate(self):
        from app.constants import NORM
        from app.normalization import LANG_PACKS

        pack = LANG_PACKS["java"]
        raw = "spring-boot-starter-data-redis"

        assert "Redis" in pack.match_names(raw, pack.clean(raw))
        assert NORM["java"]["Redis"] == "Redis"
        assert NORM["kotlin"]["Redis"] == "Redis"

    def test_kotlin_stem_cleaning(self):
        from app.constants import clean_pkg

        # Suffix -kt stripping in Kotlin
        assert clean_pkg["kotlin"]("com.example:foo-kt") == "foo"
        assert clean_pkg["kotlin"]("foo-kt") == "foo"
        # Prefix kotlin- stripping in Kotlin
        assert clean_pkg["kotlin"]("com.example:kotlin-foo") == "foo"
        assert clean_pkg["kotlin"]("kotlin-foo") == "foo"

        # Java preserves -kt and kotlin- prefix as they are specific to Kotlin
        assert clean_pkg["java"]("com.example:foo-kt") == "foo-kt"
        assert clean_pkg["java"]("com.example:kotlin-foo") == "kotlin-foo"


class TestActionPrefixes:
    def test_prefixes_resolve_through_norm_patterns(self):
        parser = DependencyParser()
        cases = [
            ("actions/create-release@v1", "GitHub Actions"),
            ("aws-actions/configure-aws-credentials@v4", "AWS SDK"),
            ("google-github-actions/auth@v2", "Google Cloud"),
            ("azure/static-web-apps-deploy@v1", "Azure"),
            ("docker/build-push-action@v5", "Docker"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, ".github/workflows/release.yml")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "actions"


class TestFamilyPatterns:
    def test_ts_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("gulp-concat", "Gulp"),
            ("grunt-contrib-clean", "Grunt"),
            ("karma-jasmine", "Karma"),
            ("rollup-plugin-terser", "Rollup"),
            ("passport-jwt", "Passport"),
            ("passport", "Passport"),
            ("vite-tsconfig-paths", "Vite"),
            ("eslint-loader", "ESLint"),
            ("css-loader", "CSS"),
            ("postcss-loader", "PostCSS"),
            ("webpack-merge", "Webpack"),
            ("babel-loader", "Babel"),
            ("babel-preset-env", "Babel"),
            ("hardhat", "Hardhat"),
            ("hardhat-ethers", "Hardhat"),
            ("hardhat-waffle", "Hardhat"),
            ("hardhat-contract-sizer", "Hardhat"),
            ("apollo-server-micro", "Apollo GraphQL"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "package.json")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "ts"

    def test_scoped_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("@testing-library/dom", "Testing Library"),
            ("@testing-library/react", "Testing Library"),
            ("@testing-library/jest-dom", "Testing Library"),
            ("@modelcontextprotocol/sdk", "MCP"),
            ("@apollo/client", "Apollo GraphQL"),
            ("@apollographql/apollo-tools", "Apollo GraphQL"),
            ("@babel/core", "Babel"),
            ("@babel/preset-env", "Babel"),
            ("@csstools/css-tokenizer", "CSS"),
            ("@openzeppelin/contracts", "OpenZeppelin"),
            ("@rolldown/plugin-babel", "Rolldown"),
            ("@supabase/supabase-js", "Supabase"),
            ("@remix-run/router", "Remix"),
            ("@azure/msal-react", "Azure"),
            ("@tauri-apps/api", "Tauri"),
            ("@shopify/polaris", "Shopify"),
            ("@ai-sdk/openai", "Vercel AI SDK"),
            ("@cloudflare/workers-types", "Cloudflare"),
            ("@tiptap/core", "Tiptap"),
            ("@protobufjs/base64", "Protocol Buffers"),
            ("@mantine/core", "Mantine"),
            ("@tensorflow/tfjs-node", "TensorFlow"),
            ("@google/genai", "Google Gemini"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "package.json")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "ts"

    def test_py_and_ruby_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("django-redis", "requirements.txt", "Django", "py"),
            ("cocoapods-core", "Gemfile", "CocoaPods", "ruby"),
        ]

        for raw, fname, expected, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == expected_lang

    def test_action_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("pnpm/action-setup@v4", "pnpm"),
            ("oven-sh/setup-bun@v2", "Bun"),
            ("github/codeql-action/init@v3", "CodeQL"),
            ("dtolnay/rust-toolchain@stable", "Rust"),
            ("Swatinem/rust-cache@v2", "Rust"),
            ("codecov/codecov-action@v3", "Codecov"),
            ("gradle/actions@v4", "Gradle"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, ".github/workflows/ci.yml")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "actions"

    def test_java_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("org.flywaydb:flyway-core", "Flyway"),
            ("flyway-database-postgresql", "Flyway"),
            ("org.apache.pdfbox:pdfbox", "Apache PDFBox"),
            ("pdfbox-tools", "Apache PDFBox"),
            ("org.apache.tika:tika-core", "Apache Tika"),
            ("io.micrometer:micrometer-registry-prometheus", "Micrometer"),
            ("io.zipkin.reporter2:zipkin-reporter-brave", "Zipkin"),
            ("net.logstash.logback:logstash-logback-encoder", "Logstash"),
            ("org.junit:junit-bom", "JUnit"),
            ("io.opentelemetry:opentelemetry-exporter-otlp", "OpenTelemetry"),
            ("software.amazon.awssdk:s3", "AWS SDK"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "pom.xml")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "java"

    def test_go_family_patterns(self):
        parser = DependencyParser()
        cases = [
            ("go.opentelemetry.io/otel/trace", "OpenTelemetry"),
            ("github.com/prometheus/client_golang/prometheus", "Prometheus"),
            ("github.com/docker/go-connections", "Docker"),
            ("k8s.io/apimachinery/pkg/apis", "Kubernetes"),
            ("sigs.k8s.io/controller-runtime", "Kubernetes"),
            ("github.com/aws/aws-sdk-go-v2/config", "AWS SDK"),
            ("go.mongodb.org/mongo-driver/bson", "MongoDB"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "go.mod")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "go"

    def test_exact_full_name_beats_broader_pattern(self):
        parser = DependencyParser()
        norm, lang = parser.normalize_pkg("vite-plugin-eslint", "package.json")
        assert norm == "ESLint"
        assert lang == "ts"


class TestScopedNoise:
    def test_scoped_noise_checks_scope_not_package_segment(self):
        parser = DependencyParser()
        cases = [
            ("@jest/globals", "Jest"),
            ("@fastify/cors", "Fastify"),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "package.json")
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == "ts"

    def test_types_scope_stays_noise(self):
        parser = DependencyParser()
        for raw in ("@types/react", "@types/node", "@typescript/typescript6"):
            norm, lang = parser.normalize_pkg(raw, "package.json")
            assert norm is None and lang is None


class TestScopedIdentity:
    def test_unknown_scopes_do_not_collapse_on_generic_leaves(self):
        parser = DependencyParser()
        for raw in ("@rakazo/core", "@uusjs/core", "@oxog/core"):
            norm, lang = parser.normalize_pkg(raw, "package.json")
            assert norm == raw, f"Expected {raw} to keep its scope, got {norm}"
            assert lang == "ts"

    def test_unnormalized_rows_preserve_scope(self):
        parser = DependencyParser()
        parser.normalize_pkg("@rakazo/core", "package.json")
        parser.normalize_pkg("@uusjs/core", "package.json")

        cleaned = {row["cleaned_name"] for row in parser.unnormalized_rows()}
        assert cleaned == {"@rakazo/core", "@uusjs/core"}

    def test_known_scopes_still_normalize(self):
        parser = DependencyParser()
        cases = [
            ("@testing-library/react", "Testing Library"),
            ("@neondatabase/serverless", "PostgreSQL"),
            ("@nestjs/common", "NestJS"),
            ("@tanstack/react-query", "React Query"),
            ("@types/react", None),
            ("@storybook/react", None),
        ]

        for raw, expected in cases:
            norm, lang = parser.normalize_pkg(raw, "package.json")
            if expected is None:
                assert norm is None and lang is None, f"{raw} should stay filtered"
            else:
                assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
                assert lang == "ts"


class TestCaseInsensitiveLookup:
    def test_case_variants_resolve(self):
        parser = DependencyParser()
        cases = [
            ("PostgreSQL", "pom.xml", "PostgreSQL", "java"),
            ("Lombok", "pom.xml", "Lombok", "java"),
            ("React", "package.json", "React", "ts"),
            ("FastAPI", "requirements.txt", "FastAPI", "py"),
            ("PYGITHUB", "requirements.txt", "GitHub", "py"),
        ]

        for raw, fname, expected, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == expected_lang

    def test_case_variants_filter_as_noise(self):
        parser = DependencyParser()
        for raw in ("PyNaCl", "PySocks"):
            norm, lang = parser.normalize_pkg(raw, "requirements.txt")
            assert norm is None and lang is None


class TestSuffixAndPrefixNormalization:
    def test_clean_stem_polyglot(self):
        from app.constants.constants import clean_stem

        cases = [
            # Universal role suffixes
            ("qdrant-client", "py", "qdrant"),
            ("redis-client", "ruby", "redis"),
            ("solana-client", "rust", "solana"),
            ("elasticsearch-client", "java", "elasticsearch"),
            ("solana-sdk", "rust", "solana"),
            ("aws-sdk", "py", "aws"),
            ("neo4j-driver", "py", "neo4j"),
            ("cassandra-driver", "java", "cassandra"),
            ("mysql-connector", "py", "mysql"),
            # Python suffixes & prefixes
            ("redis-py", "py", "redis"),
            ("kafka-python", "py", "kafka"),
            ("mysql-connector-python", "py", "mysql"),
            ("opencv-python-headless", "py", "opencv"),
            ("opencv-contrib-python", "py", "opencv"),
            ("psycopg2-binary", "py", "psycopg2"),
            ("python-dotenv", "py", "dotenv"),
            ("python-dateutil", "py", "dateutil"),
            ("py-spy", "py", "spy"),
            # Ruby suffixes & prefixes
            ("redis-rb", "ruby", "redis"),
            ("stripe-ruby", "ruby", "stripe"),
            ("ruby-openai", "ruby", "openai"),
            # Rust suffixes
            ("redis-rs", "rust", "redis"),
            ("tokio-rs", "rust", "tokio"),
            # Java & Kotlin suffixes & prefixes
            ("mysql-connector-j", "java", "mysql"),
            ("mysql-connector-java", "java", "mysql"),
            ("java-jwt", "java", "jwt"),
            # Go suffixes & prefixes
            ("go-redis", "go", "redis"),
            ("slack-go", "go", "slack"),
            ("aws-sdk-go", "go", "aws"),
            # TypeScript suffixes
            ("stripe-node", "ts", "stripe"),
            # Length guard checks: short tokens must never be over-stripped
            ("client", "py", "client"),
            ("sdk", "py", "sdk"),
            ("py", "py", "py"),
            ("go", "go", "go"),
            ("rs", "rust", "rs"),
        ]

        for raw, lang, expected in cases:
            res = clean_stem(raw, lang)
            assert res == expected, f"Failed for {raw} ({lang}): got {res}, expected {expected}"

    def test_parser_normalization_with_suffix_cleaning(self):
        parser = DependencyParser()

        cases = [
            ("qdrant-client", "requirements.txt", "Qdrant", "py"),
            ("pinecone-client", "requirements.txt", "Pinecone", "py"),
            ("weaviate-client", "requirements.txt", "Weaviate", "py"),
            ("redis-py", "requirements.txt", "Redis", "py"),
            ("opencv-python-headless", "requirements.txt", "OpenCV", "py"),
            ("redis-rb", "Gemfile", "Redis", "ruby"),
            ("mysql-connector-j", "pom.xml", "MySQL", "java"),
        ]

        for raw, fname, expected, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected, f"Expected {raw} -> {expected}, got {norm}"
            assert lang == expected_lang


class TestExpandedNoiseAndPytest:
    def test_pytest_family_grouped_by_regex_not_filtered(self):
        parser = DependencyParser()
        for raw in ("pytest", "pytest-cov", "pytest-repeat", "pytest-split", "pytest_asyncio"):
            norm, lang = parser.normalize_pkg(raw, "pyproject.toml")
            assert norm == "Pytest", f"Expected {raw} -> Pytest, got {norm}"
            assert lang == "py"
        assert parser.can_records == []

    def test_stub_and_test_support_noise_patterns_filtered(self):
        parser = DependencyParser()
        cases = [
            ("types-jsonschema", "pyproject.toml"),
            ("types-networkx", "requirements.txt"),
            ("pyarrow-stubs", "pyproject.toml"),
            ("leantoken-test-support", "Cargo.toml"),
            ("my-lib-test-support", "package.json"),
        ]
        for raw, fname in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm is None and lang is None, f"Expected {raw} to be filtered"
        assert {r["reason"] for r in parser.can_records} == {"noise_blocklist"}

    def test_reusable_workflow_path_stripped_from_actions(self):
        parser = DependencyParser()
        for raw in (
            "google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml",
            "google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml@v1.2.3",
        ):
            norm, lang = parser.normalize_pkg(raw, ".github/workflows/ci.yml")
            assert norm == "google/osv-scanner-action"
            assert lang == "actions"

    def test_workspace_prefix_filtered_only_for_unnormalized_internal_packages(self):
        parser = DependencyParser()
        for raw in ("gbrain-sim", "gbrain-bakeoff", "gbrain-store"):
            norm, lang = parser.normalize_pkg(
                raw, "Cargo.toml", repo_owner="garrytan", repo_name="gbrain"
            )
            assert norm is None and lang is None
        assert {r["reason"] for r in parser.can_records} == {"workspace_prefix"}

        # A repo named after a known framework must still resolve that framework
        norm, lang = parser.normalize_pkg(
            "fastapi", "requirements.txt", repo_owner="someone", repo_name="fastapi"
        )
        assert norm == "FastAPI"
        assert lang == "py"

        # Same owner/repo Go module self-reference is filtered
        norm, lang = parser.normalize_pkg(
            "github.com/garrytan/gbrain/pkg/db",
            "go.mod",
            repo_owner="garrytan",
            repo_name="gbrain",
        )
        assert norm is None and lang is None

    def test_tree_sitter_ast_grep_tiktoken_ag_charts_and_locator_collapse(self):
        parser = DependencyParser()
        cases = [
            ("tree-sitter", "Cargo.toml", "Tree-sitter", "rust"),
            ("tree-sitter-c", "Cargo.toml", "Tree-sitter", "rust"),
            ("web-tree-sitter", "package.json", "Tree-sitter", "ts"),
            ("tree-sitter-cli", "package.json", "Tree-sitter", "ts"),
            ("tree-sitter-wasms", "package.json", "Tree-sitter", "ts"),
            ("tree-sitter-language-pack", "pyproject.toml", "Tree-sitter", "py"),
            ("@ast-grep/napi", "package.json", "ast-grep", "ts"),
            ("@ast-grep/lang-go", "package.json", "ast-grep", "ts"),
            ("@ast-grep/lang-python", "package.json", "ast-grep", "ts"),
            ("@ast-grep/lang-rust", "package.json", "ast-grep", "ts"),
            ("tiktoken", "Cargo.toml", "Tiktoken", "rust"),
            ("js-tiktoken", "package.json", "Tiktoken", "ts"),
            ("@dqbd/tiktoken", "package.json", "Tiktoken", "ts"),
            ("rust-tiktoken", "Cargo.toml", "Tiktoken", "rust"),
            ("ag-charts-community", "package.json", "AG Charts", "ts"),
            ("ag-charts-react", "package.json", "AG Charts", "ts"),
            ("@locator/runtime", "package.json", "LocatorJS", "ts"),
            ("@locator/babel-jsx", "package.json", "LocatorJS", "ts"),
            ("wasm-bindgen", "Cargo.toml", "WebAssembly", "rust"),
            ("wasm-bindgen-futures", "Cargo.toml", "WebAssembly", "rust"),
            ("wasm-bindgen-test", "Cargo.toml", "WebAssembly", "rust"),
            ("web-sys", "Cargo.toml", "WebAssembly", "rust"),
            ("js-sys", "Cargo.toml", "WebAssembly", "rust"),
            ("serde-wasm-bindgen", "Cargo.toml", "Serde", "rust"),
            ("automerge", "Cargo.toml", "Automerge", "rust"),
            ("automerge-protocol", "Cargo.toml", "Automerge", "rust"),
            ("automerge-repo", "package.json", "Automerge", "ts"),
            ("automerge-repo-react-hooks", "package.json", "Automerge", "ts"),
            ("automerge-repo-network-broadcastchannel", "package.json", "Automerge", "ts"),
            ("@automerge/automerge-repo", "package.json", "Automerge", "ts"),
            ("requests-oauthlib", "requirements.txt", "Requests", "py"),
            ("requests-toolbelt", "pyproject.toml", "Requests", "py"),
            ("langchain-ollama", "pyproject.toml", "Ollama", "py"),
            ("llama-index-llms-mistralai", "pyproject.toml", "Mistral", "py"),
            ("llama-index-vector-stores-chroma", "pyproject.toml", "ChromaDB", "py"),
            ("ktor-client-websockets", "build.gradle.kts", "Ktor", "kotlin"),
            ("ktor-client-content-negotiation", "build.gradle.kts", "Ktor", "kotlin"),
            ("ktor-client-content-okhttp", "build.gradle.kts", "Ktor", "kotlin"),
            ("richtext-ui-material3", "build.gradle.kts", "RichText", "kotlin"),
            ("richtext-commonmark", "build.gradle.kts", "RichText", "kotlin"),
            ("dbus-java-transport-junixsocket", "build.gradle.kts", "dbus", "kotlin"),
        ]
        for raw, fname, expected, expected_lang in cases:
            norm, lang = parser.normalize_pkg(raw, fname)
            assert norm == expected, f"Expected {raw} ({fname}) -> {expected}, got {norm}"
            assert lang == expected_lang


def test_corrected_package_aliases_have_independent_identities():
    from app.constants import slug_for
    from app.constants.languages.rust import NOISE_RUST, NORM_RUST
    from app.constants.no_logo import NO_LOGO_EXPECTED

    parser = DependencyParser()
    for raw, manifest, name, slug in (
        ("prettier-plugin-tailwindcss", "package.json", "Prettier", "prettier"),
        ("date-fns", "package.json", "date-fns", "datefns"),
        ("dayjs", "package.json", "Day.js", "dayjs"),
        ("mcp", "pyproject.toml", "MCP", "modelcontextprotocol"),
        ("fastmcp", "pyproject.toml", "FastMCP", "fastmcp"),
        ("requests", "requirements.txt", "Requests", "requests"),
        ("bcrypt", "package.json", "Bcrypt", "bcrypt"),
        ("black", "requirements.txt", "Black", "black"),
        ("flake8", "requirements.txt", "Flake8", "flake8"),
        ("mypy", "requirements.txt", "Mypy", "mypy"),
        ("pylint", "requirements.txt", "Pylint", "pylint"),
        ("beautifulsoup4", "requirements.txt", "Beautiful Soup", "beautifulsoup4"),
    ):
        norm, _ = parser.normalize_pkg(raw, manifest)
        assert norm == name
        assert slug_for(norm) == slug

    assert not (NOISE_RUST & NORM_RUST.keys())
    assert not ({"viper", "logrus"} & NO_LOGO_EXPECTED)
