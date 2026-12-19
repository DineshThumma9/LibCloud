"""Curated identities that do not have (and should not need) a brand logo.

These packages are skipped during resolution: no catalog, registry, or GitHub
requests are made for them. They are reported under ``no_logo_expected`` with
their own count, never as failures. ``fire`` below is Google's python-fire
library, not any branded product.

Keep this list conservative. If a package has a recognizable brand, leave it
out and fix the mapping instead.
"""

from __future__ import annotations

import re

# Utilities, CLIs, polyfills, and low-level libraries without a brand mark.
# Grouped by ecosystem only for readability; matching is by lowercased name.
NO_LOGO_EXPECTED: frozenset[str] = frozenset(
    {
        # npm tooling / small utilities
        "ansi-colors", "ansi-regex", "ansi-styles", "argparse", "auto-bind",
        "bidi-js", "camelcase", "case-sensitive-paths-webpack-plugin", "cbor",
        "change-case", "chalk", "classnames", "clean-webpack-plugin",
        "cli-boxes", "cli-highlight", "cli-table3", "code-excerpt",
        "commander", "concurrently", "cross-env", "deepmerge", "defuddle",
        "del", "diff", "dotenv", "es-module-lexer", "fast-glob", "fflate",
        "figures", "file-type", "fire", "get-east-asian-width", "glob", "gray-matter",
        "https-proxy-agent", "http-proxy-agent", "http-proxy-middleware",
        "identity-obj-proxy", "ignore", "indent-string", "inject-loader",
        "jasmine-spec-reporter", "jmespath", "jshint-stylish", "jszip",
        "load-grunt-tasks", "lowlight", "mammoth", "markdown-table",
        "merge-stream", "mime", "minimatch", "mkdirp", "nanoid",
        "node-uuid", "npm-run-all", "open", "optimize-css-assets-webpack-plugin",
        "ora", "p-limit", "p-map", "pnp-webpack-plugin", "pngjs",
        "pretty-bytes", "qrcode", "qrcode-terminal", "qrcode.react",
        "querystring", "resolve-url-loader", "rimraf", "safe_yaml",
        "script-ext-html-webpack-plugin", "semver", "shell-quote", "shelljs",
        "simple-git", "@stomp/stompjs", "stompjs", "stream-chain", "stream-json", "string-similarity",
        "string-width", "strip-ansi", "tar", "tmp", "tsc", "tsc-watch",
        "catw", "copyfiles", "icqq",
        "tsconfig-paths", "tsup", "tldts", "uax29", "uuid", "watch",
        "wrap-ansi", "xml2js", "xlsx-js-style", "yargs",
        # Small utilities with no brand mark (from the 5-developer run analysis)
        "acorn-dynamic-import", "args", "basic-auth", "blob", "child_pty",
        "circular-json", "cli-prompt", "cli-table", "clone", "colors",
        "comma-number", "compass_radix", "component-builder", "component-emitter",
        "console-group", "copy-text-to-clipboard", "copy-to-clipboard",
        "create-react-context", "drupal-jsonapi-params", "email-regex",
        "express3-handlebars", "fastestsmallesttextencoderdecoder", "findit",
        "front-matter", "gifencoder", "github-slugger", "gzip-size",
        "insert-css", "invariant", "isolated-vm", "isomorphic-unfetch",
        "jsan", "jscoverage", "keypress", "libdeflater", "load-script",
        "lodepng", "magic-string", "map-stream", "mincer", "minimist",
        "mimetype", "nanoid-dictionary", "neuquant", "omggif", "optimist",
        "os-homedir", "parse-github-url", "partialify", "pluralize",
        "query-string", "queue3", "raf", "reading-time", "redis-semaphore",
        "render-markdown-js", "require-dir", "serve-static", "should",
        "talc", "term.js", "then-sleep", "time-ago", "time-grunt",
        "transitionend-property", "typeface-inter", "uglify-js", "uid2",
        "unfetch", "vlq", "warning", "watch-cli", "yaml-rust2", "zune-jpeg",
        "jpeg-encoder", "@ianvs/prettier-plugin-sort-imports",
        "@sindresorhus/slugify", "arrify", "autobind-decorator",
        "builtin-modules", "busboy", "clipboardy", "cpy", "cpy-cli",
        "csv-parser", "dandy", "debounce-fn", "es6-promise",
        "fast-levenshtein", "filenamify", "get-port", "glamor", "globby",
        "hoist-non-react-statics", "is-builtin-module", "js-confetti",
        "leven", "md5-hex", "mem", "nedo-web-sim", "node-html-parser",
        "p-memoize", "pify", "proxyquire", "recast", "redent",
        "regenerator-runtime", "set-cookie-parser", "slash",
        "start-server-and-test", "strip-indent", "strip-json-comments",
        "superb", "svg-parser", "through2", "unique-random-array",
        "unused-filename", "user-home", "vd", "vinyl-buffer",
        "vinyl-source-stream",
        "bgutils-js", "blue-tape", "cronstrue", "ipaddr.js", "iron-session",
        "locale", "ogl", "pdf-parse", "pdfkit", "safe-utils", "set-value",
        "zombie",
        # Brandless npm utilities (from Dec 19 scan audit)
        "an-uuid", "ansi-to-html", "any-shell-escape", "api-check",
        "await-url", "btoa", "child-process-promise", "cli-progress",
        "cli-progress-bar", "client-zip", "close-with-grace", "copy-paste",
        "csvtojson", "deep-extend", "dequal", "directory-tree", "dns-equal",
        "dns-txt", "doctoc", "emoji-strip", "enforce-unique", "faithful-exec",
        "fast-sort", "file-exists", "find-root", "glob-promise", "hash-wasm",
        "hast-util-to-html", "is-ci-cli", "is-html", "is-windows",
        "js2xmlparser", "json-stringify-safe", "kill-port", "match-sorter",
        "matchdep", "md5-hash", "memory-cache", "multicast-dns",
        "multicast-dns-service-types", "multiparty", "mv", "ncp", "node-id3",
        "normalize-url", "npm-check", "npm-shrinkwrap", "nps-utils",
        "onchange", "open-graph-scraper", "opn-cli", "p-props", "p-retry",
        "parse-author", "path-exists", "path-here", "path-is-absolute",
        "path-parse", "project-name-generator", "ps-tree", "publish-latest",
        "read-pkg-up", "remove-accents", "replace-in-file", "repo-path-parse",
        "require-from-string", "requireindex", "requirejs-text",
        "screenshot-stream", "set-interval-async", "shell-escape", "shx",
        "slugify", "sort-by", "sort-package-json", "spawn-command",
        "spawn-default-shell", "thirty-two", "throttle-debounce",
        "tiny-invariant", "unzipper", "url-regex", "use-interval", "wait-on",
        "workerize", "workerize-loader",
        # Python tooling / libraries without a brand mark
        "edge-tts", "flash-attn", "jieba", "kafka-logging-handler",
        "material-ui-dropzone", "mathruler", "protobuf", "pydensecrf", "pydub",
        "pylatexenc", "rouge-chinese", "sentencepiece", "soundfile",
        "tensorboardx", "tyro", "whitenoise", "yapf",
        "automat", "branca", "codespell", "docx2txt", "httpx-socks", "iso639",
        "json-logger", "langdetect", "ordered-set", "pathlib", "pdfplumber",
        "pycountry", "pyperclip", "pyproject-toml", "simplification",
        "socksio", "speech-recognition",
        "lxml_html_clean", "multitasking", "sgmllib3k", "tinysegmenter",
        # Go / Rust low-level helpers
        "afero", "doublestar", "flume", "foreign-types", "godotenv",
        "grep-searcher", "lumberjack.v2", "logr", "logrus", "os_pipe",
        "procfs", "reflect2", "rlimit", "slog-shim", "stdr", "strcase",
        "viper", "vt100", "ureq", "x11rb",
        "ansi-parser", "cascadia", "circl", "cron", "debounce", "fasttemplate",
        "gomusicbrainz", "goquery", "gosod", "keyring", "nanojson", "native-tls",
        "reflector", "safehtml", "smbj", "streaming-iterator", "stringish",
        "uritemplate", "webview2-com", "winloader", "winres", "wiremock",
        # GitHub Actions utilities without a brand mark
        "ad-m/github-push-action", "bahmutov/npm-install",
        "cycjimmy/semantic-release-action", "dorny/paths-filter",
        "ilammy/setup-nasm", "platane/snk", "sebrollen/toml-action",
        "taiki-e/install-action",
        # Ruby helpers
        "highline", "public_suffix", "redcarpet", "kramdown", "tzinfo-data",
        # Brandless utilities from 20-user audit
        "apscheduler", "cupertino_icons", "fluent-ffmpeg", "flutter_lints",
        "sha1", "tzlocal", "youtube-transcript-api",
    }
)

# Names that are roles, not identities: even when a source returns a logo for
# one of these bare words it is almost always the wrong project.
GENERIC_IDENTITY_NAMES: frozenset[str] = frozenset(
    {
        "adapter", "adapters", "api", "app", "auth", "build", "cache",
        "cli", "client", "common", "compiler", "config", "configs", "core",
        "data", "database", "db", "dev", "gateway", "http", "https",
        "json", "lib", "libs", "main", "mail", "model", "models", "node",
        "parser", "plugin", "plugins", "protocol", "provider", "providers",
        "runtime", "schema", "sdk", "server", "service", "services",
        "shared", "starter", "test", "tests", "tool", "tools", "types",
        "ui", "util", "utils", "validation", "web", "xml", "yaml",
    }
)

# Platform-specific builds of a real package: <brand>-<os>-<arch>.
_PLATFORM_SUFFIX = re.compile(
    r"-(darwin|linux|win32|windows|android|freebsd|openbsd|sunos)"
    r"-(x64|x86|ia32|arm64|armv7|arm|universal|musl)$",
    re.IGNORECASE,
)

# A Go major-version segment that survived normalization ("v5", "v2").
_VERSION_ONLY = re.compile(r"^v\d+$")


def is_no_logo_expected(norm_name: str) -> bool:
    return (norm_name or "").strip().lower() in NO_LOGO_EXPECTED


def is_generic_identity(norm_name: str, raw_name: str = "", dep_origin: str = "") -> bool:
    """Return True when the lookup name is a role word rather than a brand."""
    name = (norm_name or "").strip().lower()
    if not name:
        return True
    if name in GENERIC_IDENTITY_NAMES:
        return True
    if _PLATFORM_SUFFIX.search(name):
        return True
    if _VERSION_ONLY.match(name):
        return True

    raw = (raw_name or "").strip().lower()
    if raw.startswith("@") and "/" in raw:
        leaf = raw.split("/", 1)[1].split("@", 1)[0]
        if leaf in GENERIC_IDENTITY_NAMES:
            return True
    if dep_origin == "go" and "github.com/" in raw:
        leaf = raw.rstrip("/").rsplit("/", 1)[-1]
        if leaf in GENERIC_IDENTITY_NAMES:
            return True
    return False
