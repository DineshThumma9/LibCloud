import re

SLUG_MAP = {
    # Java / Spring
    "Spring Boot": "springboot",
    "Spring Security": "springsecurity",
    "WebSockets": "socketdotio",
    "JPA / Hibernate": "hibernate",
    "MongoDB": "mongodb",
    "Neo4j": "neo4j",
    "Redis": "redis",
    "GraphQL": "graphql",
    "OAuth2": "auth0",
    "PostgreSQL": "postgresql",
    "MySQL": "mysql",
    "H2 Database": "h2database",
    "OpenAPI / Swagger": "swagger",
    "OpenAPI": "openapiinitiative",
    "JWT": "jsonwebtokens",
    "Jackson": "spring",
    "Gson": "google",
    "OkHttp": "square",
    "Apache HttpClient": "apache",
    "MapStruct": "mapstruct",
    "Apache Kafka": "apachekafka",
    "gRPC": "grpc",
    "Docker": "docker",
    # Python — web
    "FastAPI": "fastapi",
    "Flask": "flask",
    "Django": "django",
    "Werkzeug": "https://raw.githubusercontent.com/pallets/werkzeug/HEAD/docs/_static/werkzeug-icon.svg",
    "Starlette": "starlette",
    "Tornado": "tornado",
    "Uvicorn": "uvicorn",
    "Gunicorn": "gunicorn",
    "Jinja": "jinja",
    "Git": "git",
    "AG Charts": "ag-charts-community",
    "LocatorJS": "@locator/runtime",
    "ast-grep": "@ast-grep/napi",
    "Automerge": "automerge",
    # Python — data / ML
    "SQLAlchemy": "sqlalchemy",
    "Tortoise ORM": "python",
    "Alembic": "sqlalchemy",
    "Qdrant": "qdrant",
    "Groq": "groq",
    "Android": "android",
    "libuv": "libuv",
    "SockJS": "sockjs",
    "FastMCP": "fastmcp",
    "MCP": "modelcontextprotocol",
    "Astryx": "astryx",
    "Beautiful Soup": "python",
    "ChromaDB": "chroma",
    "Pinecone": "pinecone",
    "Weaviate": "weaviate",
    "NumPy": "numpy",
    "Pandas": "pandas",
    "Polars": "polars",
    "SciPy": "scipy",
    "Scikit-Learn": "scikitlearn",
    "PyTorch": "pytorch",
    "TensorFlow": "tensorflow",
    "Keras": "keras",
    "LightGBM": "lightgbm",
    "XGBoost": "xgboost",
    "CatBoost": "catboost",
    "Optuna": "optuna",
    "OpenCV": "opencv",
    "SQLite": "sqlite",
    "PostCSS": "postcss",
    "Oxlint": "oxc",
    "urllib3": "urllib3",
    "ReportLab": "reportlab",
    "CodeMirror": "codemirror",
    "jsPDF": "jspdf",
    "React Native": "reactnative",
    "python-docx": "https://cdn.jsdelivr.net/gh/vscode-icons/vscode-icons/icons/file_type_word.svg",
    "python-pptx": "https://cdn.jsdelivr.net/gh/vscode-icons/vscode-icons/icons/file_type_powerpoint.svg",
    "Word": "https://cdn.jsdelivr.net/gh/vscode-icons/vscode-icons/icons/file_type_word.svg",
    "PowerPoint": "https://cdn.jsdelivr.net/gh/vscode-icons/vscode-icons/icons/file_type_powerpoint.svg",
    "MoviePy": "https://raw.githubusercontent.com/Zulko/moviepy/HEAD/docs/_static/medias/logo.png",
    # Python — LLMs / cloud / misc
    "OpenAI": "openai",
    "Anthropic": "anthropic",
    "Mistral": "mistral",
    "LangChain": "langchain",
    "LangGraph": "langchain",
    "LlamaIndex": "llama-index",
    "OpenTelemetry": "opentelemetry",
    "Fontsource": "fontsource",
    "OpenStreetMap": "openstreetmap",
    "Ollama": "ollama",
    "OpenRouter": "openrouter",
    "Cohere": "cohere",
    "Together": "together",
    "Voyage AI": "voyageai",
    "mistral": "mistral",
    "chroma": "chroma",
    "Hugging Face": "huggingface",
    "Pydantic": "pydantic",
    "Celery": "celery",
    "RQ": "python",
    "Taskiq": "taskiq",
    "Sentry": "sentry",
    "PostHog": "posthog",
    "HTTPX": "httpx",
    "Requests": "pypi",
    "Aiohttp": "aiohttp",
    "AWS SDK": "amazonwebservices",
    "AWS CDK": "amazonwebservices",
    "Sharp": "sharp",
    "Imagemin": "imagemin",
    "Gatsby": "gatsby",
    "Stripe": "stripe",
    "Firebase": "firebase",
    "Google": "google",
    "Google Cloud": "googlecloud",
    "Google Gemini": "googlegemini",
    "Oracle": "oracle",
    "SonarQube": "sonarqube",
    # JS/TS — frontend frameworks
    "React": "react",
    "Next.js": "nextdotjs",
    "Node.js": "nodedotjs",
    "HeroUI": "heroui",
    "Vue.js": "vuedotjs",
    "Nuxt.js": "nuxtdotjs",
    "Svelte": "svelte",
    "SvelteKit": "svelte",
    "Angular": "angular",
    # JS/TS — backend
    "Express": "express",
    "NestJS": "nestjs",
    "Fastify": "fastify",
    "Koa": "koa",
    "Hono": "hono",
    # JS/TS — UI
    "Tailwind CSS": "tailwindcss",
    "Bootstrap": "bootstrap",
    "Chakra UI": "chakraui",
    "Material UI": "mui",
    "ShadCN": "shadcnui",
    "Styled Components": "styledcomponents",
    "Radix UI": "radixui",
    # JS/TS — state / fetching
    "Redux": "redux",
    "Zustand": "zustand",
    "MobX": "mobx",
    "React Query": "reactquery",
    "SWR": "swr",
    # JS/TS — DB / ORM
    "Prisma": "prisma",
    "Drizzle ORM": "drizzle",
    "TypeORM": "typeorm",
    "Sequelize": "sequelize",
    "Apollo GraphQL": "apollographql",
    "tRPC": "trpc",
    # JS/TS — auth / utils
    "Zod": "zod",
    "Yup": "javascript",
    "Axios": "axios",
    "Socket.io": "socketdotio",
    "Bcrypt": "javascript",
    "Lodash": "lodash",
    # Animation & UI Icons / Utilities
    "GSAP": "greensock",
    "Lucide": "lucide",
    "Vite": "vite",
    "Lottie": "lottiefiles",
    "React Router": "reactrouter",
    "Remark": "remark",
    "Unified": "unified",
    "Astro": "astro",
    "Expo": "expo",
    # CI/CD & Cloud
    "GitHub Actions": "githubactions",
    "GitHub": "github",
    "Azure": "azure",
    # Java Testing & Dev
    "JUnit": "junit5",
    "Apache PDFBox": "apachepdfbox",
    "Apache Tika": "apachetika",
    "Flyway": "flyway",
    "REST-Assured": "rest-assured",
    "Lombok": "lombok",
    # Search & LLMs
    "DuckDuckGo": "duckduckgo",
    "Gemini": "googlegemini",
    "Vercel AI SDK": "vercel",
    # Testing & QA
    "Playwright": "playwright",
    "Pytest": "pytest",
    "Jest": "jest",
    "Vitest": "vitest",
    "Cypress": "cypress",
    "Testing Library": "testinglibrary",
    # Linters & Formatters
    "Ruff": "ruff",
    "ESLint": "eslint",
    "Prettier": "prettier",
    "Black": "python",
    "Flake8": "python",
    "Mypy": "python",
    "Pylint": "python",
    "isort": "python",
    # Go
    "Gin": "gin",
    "Fiber": "gofiber",
    "GORM": "gorm",
    "Go": "go",
    # Rust
    "Tokio": "tokio",
    "Actix": "actix",
    "Tauri": "tauri",
    "Yew": "yew",
    "Rust": "rust",
    # Ruby
    "Ruby on Rails": "rubyonrails",
    "Sinatra": "sinatra",
    "Sidekiq": "sidekiq",
    "RSpec": "rspec",
    "Ruby": "ruby",
    "RuboCop": "rubocop",
    # Kotlin
    "Ktor": "ktor",
    "Kotlin": "kotlin",
    "Retrofit": "square",
}


def slug_for(norm_name: str) -> str:
    """Resolve canonical package name to its icon slug or case-preserving URL."""
    slug = SLUG_MAP.get(norm_name, norm_name)
    if not slug.startswith(("http://", "https://")):
        slug = slug.lower()
    return slug


_DOMAIN_SUFFIX_RE = re.compile(r"\.(?:io|js|ts|py|rs|dev|org|com)$")
_AFFIX_RE = re.compile(
    r"(?:-theme-.*|-plugin-.*|-preset-.*|-adapter-.*|-to-.*"
    r"|-(?:theme|plugin|preset|loader|adapter|client|sdk|core|cli|tagging|seo|linter|deck|sass|stylus))$"
)


def fallback_brand_candidates(norm_name: str, slug: str) -> list[str]:
    """Generate ordered parent-brand fallback slugs from affixes and @scope."""
    seen: list[str] = []
    base_inputs = [s.strip().lower() for s in (slug, norm_name) if s and not s.startswith(("http://", "https://"))]
    primary = set(base_inputs)

    def _add(cand: str) -> None:
        cand = cand.strip("-._/")
        if len(cand) >= 3 and cand not in primary and cand not in seen:
            seen.append(cand)

    for item in base_inputs:
        if item.startswith("@") and "/" in item:
            scope, leaf = item[1:].split("/", 1)
            _add(scope)
            stripped_leaf = _AFFIX_RE.sub("", _DOMAIN_SUFFIX_RE.sub("", leaf))
            _add(stripped_leaf)
            continue

        cur = _DOMAIN_SUFFIX_RE.sub("", item)
        _add(cur)
        while True:
            nxt = _AFFIX_RE.sub("", cur)
            if nxt == cur or len(nxt) < 3:
                break
            _add(nxt)
            cur = nxt

    return seen

