NOISE_TS = {
    # Testing shims
    "puppeteer", "jasmine",
    # --- @types/* stubs ---
    # clean_pkg strips "@types/" → "types", so one entry catches them all.
    # Individual entries kept for clarity / direct package.json hits.
    "types",
    "@types/node", "@types/react", "@types/react-dom", "@types/jest",
    "@types/express", "@types/cors", "@types/lodash", "@types/supertest",
    "@types/uuid", "@types/bcrypt", "@types/multer", "@types/passport",
    "@types/cookie-parser", "@types/morgan", "@types/compression",
    # Compilers & type checkers
    "typescript", "ts-node", "tsx", "tsc-alias",
    # Build tools & bundlers
    "esbuild",
    "swc",                      # @swc/* → "swc" after clean
    # CSS tooling & micro-utilities
    "autoprefixer",
    "clsx", "class-variance-authority", "tailwind-merge", "globals",
    "tw-animate-css", "emotion",
    "bun-plugin-tailwind", "cors", "cros",
    # Dev utilities
    "nodemon", "ts-node-dev", "concurrently", "rimraf", "cross-env",
    "dotenv", "dotenv-cli", "env-cmd", "husky", "lint-staged",
    "npm-check-updates", "patch-package", "madge", "use-stick-to-bottom", "tokenlens",
    "eventsource-parser", "lru-cache", "nanoid", "ms",
    # Excluded library with duplicate branding
    "streamdown",
    # Script names & package.json top-level properties (in case of malformed json regex fallback)
    "name", "version", "type", "dev", "lint", "preview", "typecheck", "scripts", "build",
    # Micro CSS / scroll animation utilities
    "aos",
    # Runtime shims / low-level
    "tslib", "core-js", "object-assign",
    # Storybook
    "storybook",                # @storybook/* → "storybook" after clean
    # Brandless utilities / typos
    "brace", "cryptr", "db", "dotted-map", "expresss", "file-saver", "forge",
    "fs-extra", "glob", "html2pdf.js", "install", "link-check", "mini-svg-data-uri",
    "noble-hashes", "poseidon-solidity", "prompt-sync", "public-ip", "readline",
    "simplex-noise", "tls", "tweetnacl-util", "typewriter-effect",
    "mini-css-extract-plugin",
    # Low-level primitives & build core
    "bufferutil", "utf-8-validate", "ws", "stream", "supports-color",
    "swc-node", "@swc-node/register", "express-http-proxy",
    "metro-react-native-babel-preset",
    "env",

    "pmmmwh", "react-refresh-webpack-plugin", "@pmmmwh/react-refresh-webpack-plugin",
    "jest-util", "jest-environment-node",
    "aashutoshrathi", "word-wrap", "@aashutoshrathi/word-wrap",
    "reflect-metadata", "source-map-support", "better-sqlite3",
    "repo", "@repo/typescript-config", "typescript-config",
    # Brandless plumbing, polyfills & type stubs (from Dec 7 scan audit)
    "idb", "fake-indexeddb", "adm-zip", "debug", "simple-git-hooks",
    "co", "function-bind", "opn", "whatwg-fetch", "uri-templates",
    "connect-history-api-fallback", "friendly-errors-webpack-plugin",
    "node-sass", "@webbtc/webln-types", "@nostrify/types",
    "vue-component-type-helpers", "@docusaurus/module-type-aliases",
    # Test/coverage/build/runtime plumbing (from 20-user audit)
    "prop-types", "istanbul", "c8", "tap-spec", "jsx-loader", "is-ci",
    # Build/test/macro/internal plumbing (from Dec 19 scan audit)
    "inline-manifest-webpack-plugin", "isparta", "isparta-loader",
    "pluggable-babel-eslint", "mq-polyfill", "condition-node-version",
    "codegen.macro", "import-all.macro", "ms.macro", "preval.macro",
    "test-data-bot", "@jackfranklin/test-data-bot", "mdx-test-data",
    "mocha-mongoose", "cypress-hmr-restarter", "vitest-mock-extended",
    "chai-string", "kcd-common-tools", "kcd-scripts",
    "@kcd-internal/search-shared", "@kentcdodds/md-temp",
    "@kentcdodds/tmp-random-number-2",
}



NORM_TS = {
    # --- Frontend Frameworks ---
    "react": "React",
    "react-dom": "React",
    # react-router family: all consolidate to React (it's the ecosystem)
    "react-router": "React",
    "react-router-dom": "React",
    "react-router-native": "React",
    # react utility libs that signal React usage
    "react-hook-form": "React",
    "react-icons": "React",
    "react-helmet": "React",
    "react-helmet-async": "React",
    "react-hot-toast": "React",
    "react-toastify": "React",
    "react-dropzone": "React",
    # Next.js and its ecosystem
    "next": "Next.js",
    "next-auth": "Next.js",     # auth layer built for Next.js
    "next-themes": "Next.js",
    "next-i18next": "Next.js",
    # Vue / Nuxt
    "vue": "Vue.js",
    "vue-router": "Vue.js",
    "pinia": "Vue.js",          # official Vue state manager
    "vuex": "Vue.js",
    "nuxt": "Nuxt.js",
    "nuxtjs": "Nuxt.js",        # @nuxtjs/* → "nuxtjs" after clean
    # Svelte / SvelteKit
    "svelte": "Svelte",
    "sveltejs": "SvelteKit",    # @sveltejs/* → "sveltejs" after clean
    # Angular
    "angular": "Angular",       # @angular/* → "angular" after clean
    # Astro
    "astro": "Astro",
    "astrojs": "Astro",
    # --- Backend & Runtimes ---
    "express": "Express",
    "nestjs": "NestJS",         # @nestjs/* → "nestjs" after clean
    "fastify": "Fastify",
    "hookform":"reacthookform",
    "koa": "Koa",
    "hono": "Hono",
    "elysia": "Hono",           # Bun-native, same class
    # --- UI Libraries & Styling ---
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "tailwindcss-animate": "Tailwind CSS",
    "postcss": "PostCSS",
    "ai": "Vercel AI SDK",
    "bootstrap": "Bootstrap",
    "chakra-ui": "Chakra UI",   # @chakra-ui/* → "chakra-ui" after clean
    "mui": "Material UI",       # @mui/* → "mui" after clean
    "shadcn-ui": "ShadCN",
    "shadcn": "ShadCN",
    "cmdk": "ShadCN",
    "sonner": "React",
    "react-responsive": "React",
    "react-infinite-scroll-component": "React",
    "dockerode": "Docker",
    "radix-ui": "Radix UI",     # @radix-ui/* → "radix-ui" after clean
    "styled-components": "Styled Components",   # @emotion/* → "emotion" after clean
    "headlessui": "Tailwind CSS",     # @headlessui/* → always used with Tailwind
    "lucide-react": "Lucide",
    "lucide": "Lucide",
    "gsap": "GSAP",
    "vite": "Vite",
    "vitejs": "Vite",
    "litesvm-linux-x64-gnu":"litesvm",
    # --- State & Data Fetching ---
    "redux": "Redux",
    "reduxjs": "Redux",         # @reduxjs/* → "reduxjs" after clean
    "redux-toolkit": "Redux",
    "zustand": "Zustand",
    "mobx": "MobX",
    "mobx-react-lite": "MobX",
    "tanstack": "React Query",  # @tanstack/* → "tanstack" after clean
    "react-query": "React Query",
    "swr": "SWR",
    # --- Databases & ORMs ---
    "prisma": "Prisma",
    "drizzle-orm": "Drizzle ORM",
    "typeorm": "TypeORM",
    "sequelize": "Sequelize",
    "mongoose": "MongoDB",
    "mongodb": "MongoDB",
    "pg": "PostgreSQL",
    "postgres": "PostgreSQL",
    "neondatabase": "PostgreSQL",  # Neon serverless postgres
    "mysql2": "MySQL",
    "redis": "Redis",
    "ioredis": "Redis",
    "upstash": "Redis",         # @upstash/* → "upstash" (Redis-over-HTTP)
    "neo4j-driver": "Neo4j",
    # --- GraphQL & RPC ---
    "graphql": "GraphQL",
    "apollo": "Apollo GraphQL", # @apollo/* → "apollo" after clean
    "apollo-server": "Apollo GraphQL",
    "apollo-server-express": "Apollo GraphQL",
    "apollo-client": "Apollo GraphQL",
    "trpc": "tRPC",             # @trpc/* → "trpc" after clean
    # --- Auth ---
    "jsonwebtoken": "JWT",
    "jose": "JWT",
    "bcrypt": "Bcrypt",
    "bcryptjs": "Bcrypt",
    "passport": "Passport",     # auth middleware is its own brand
    # --- Utils ---
    "zod": "Zod",
    "yup": "Yup",
    "valibot": "Zod",           # same category as Zod
    "aws-sdk": "AWS SDK",
    "aws-cdk": "AWS CDK",
    "aws-cdk-lib": "AWS CDK",
    "sharp": "Sharp",
    "gatsby": "Gatsby",
    "axios": "Axios",
    "axois": "Axios",
    "socket.io": "Socket.io",
    "socket.io-client": "Socket.io",
    "lodash": "Lodash",
    "lodash-es": "Lodash",
    "date-fns": "React",        # date utility almost always with React
    "dayjs": "React",
    # --- Monitoring & Analytics ---
    "sentry": "Sentry",
    "posthog": "PostHog",
    # --- Markdown & Content ---
    "remark": "Remark",
    "remark-parse": "Remark",
    "remark-stringify": "Remark",
    "remark-gfm": "Remark",
    "remark-math": "Remark",
    "remark-breaks": "Remark",
    "remark-html": "Remark",
    "remark-rehype": "Remark",
    "rehype": "Remark",
    "rehype-highlight": "Remark",
    "rehype-katex": "Remark",
    "rehype-mathjax": "Remark",
    "rehype-stringify": "Remark",
    "rehype-raw": "Remark",
    "react-markdown": "Remark",
    "unified": "Remark",
    # --- Testing & QA ---
    "playwright": "Playwright",
    "jest": "Jest",
    "ts-jest": "Jest",
    "vitest": "Vitest",
    "cypress": "Cypress",
    # --- Linters & Formatters ---
    "eslint": "ESLint",
    "eslint-plugin-react": "ESLint",
    "eslint-plugin-react-hooks": "ESLint",
    "eslint-plugin-react-refresh": "ESLint",
    "eslint-plugin-turbo": "ESLint",
    "vite-plugin-eslint": "ESLint",
    "typescript-eslint": "ESLint",
    "oxlint": "Oxlint",
    "prettier": "Prettier",
    # Sockets, Design & Mobile
    "codemirror": "CodeMirror",
    "uiw": "CodeMirror",
    "jspdf": "jsPDF",
    "jspdf-autotable": "jsPDF",
    "react-native": "React Native",
    "react-native-safe-area-context": "React Native",
    "react-native-screens": "React Native",
    "react-native-svg": "React Native",
    "react-native-web": "React Native",
    "sockjs-client": "SockJS",
    "sockjs": "SockJS",
    "astryxdesign": "Astryx",
    "astryx": "Astryx",
    "android-sdk": "Android",
    "osmbonuspack": "OpenStreetMap",
    "osmdroid-android": "OpenStreetMap",
    "osmdroid": "OpenStreetMap",
    # --- Wrapper / plugin aliases (parent brand) ---
    "ts-mocha": "Mocha",
    "hardhat-gas-reporter": "Hardhat",
    "react-lottie": "Lottie",
    "connect-mongo": "MongoDB",
    "multer-storage-cloudinary": "Cloudinary",
    "react-spotify-embed": "Spotify",



    
    "react-github-calendar": "GitHub",
    "redux-persist": "Redux",
    "next-pwa": "Next.js",
    "bcrypt-ts": "Bcrypt",
    "react-chartjs-2": "Chart.js",
    # --- Express middleware without own logo ---
    "connect-flash": "Express",
    "cookieparser": "Express",
    "ejs-mate": "Express",
    "request-ip": "Express",
    "method-override": "Express",
    "multer": "Express",
    "passport-local-mongoose": "MongoDB",
    "use-sound": "React",
    "fs": "Node.js",
    "expo": "Expo",
    "firebase": "Firebase",
    "expo-constants": "Expo",
    "nextui-org": "HeroUI",
    "tabler": "Tabler Icons",
    "resvg": "Resvg",
    "heroicons": "Heroicons",
    # --- UI, charts, motion & AI SDKs (from Dec 7 scan audit) ---
    "d3": "D3",
    "recharts": "Recharts",
    "embla-carousel-react": "Embla Carousel",
    "motion": "Framer",
    "framer-motion": "Framer",
    "openai": "OpenAI",
}

