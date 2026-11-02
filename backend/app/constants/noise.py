


NOISE_RUBY = {
    "bundler", "rake", "bootsnap", "zeitwerk",
    # Stdlib gems that are frequently listed explicitly
    "json", "psych", "logger", "ostruct", "stringio", "strscan", "set",
    "date", "time", "fileutils", "pathname", "tmpdir", "tempfile",
    "securerandom", "digest", "openssl", "base64", "uri", "net-http",
    "net-http-persistent", "httpclient", "concurrent-ruby", "ice_nine",
    "memoist", "memoery", "matrix", "prime", "rss", "rexml", "ffi",
    "racc", "io-console", "reline", "irb", "did_you_mean",
    "error_highlight", "syntax_suggest", "debug",
    # Test, coverage, and dev plumbing (branded gems stay visible)
    "test-unit", "factory_bot", "factory_bot_rails", "faker",
    "simplecov", "simplecov-html", "webmock", "vcr", "rack-test",
    "database_cleaner", "database_cleaner-active_record",
    "shoulda-matchers", "parallel_tests", "pry", "pry-byebug",
    "byebug", "listen", "spring", "standard", "brakeman",
    "bundler-audit",
}


NOISE_RUST = {
    # Errors, macros, compile-time plumbing
    "anyhow", "thiserror", "thiserror-impl", "eyre", "color-eyre", "miette",
    "snafu", "snafu-derive", "error-chain", "failure", "displaydoc",
    "quick-error", "proc-macro2", "quote", "syn", "paste", "cfg-if",
    "bitflags", "lazy_static", "once_cell", "static_assertions",
    "derive_more", "strum", "strum_macros", "darling", "darling_core",
    "darling_macro",
    # Collections, hashing, numeric helpers
    "ahash", "rustc-hash", "fxhash", "fnv", "indexmap", "hashbrown",
    "smallvec", "arrayvec", "tinyvec", "either", "itertools", "memchr",
    "byteorder", "bytes", "bytemuck", "zerocopy", "zerocopy-derive",
    "num-traits", "num-integer", "num-bigint", "num-complex",
    "num-rational", "num-cpus", "typenum", "generic-array", "approx",
    "ordered-float", "lexical", "lexical-core", "ryu", "itoa", "dtoa",
    "uuid", "ulid", "nanoid", "getrandom", "fastrand",
    # Filesystem, paths, process, OS bindings
    "libc", "nix", "rustix", "errno", "io-lifetimes", "linux-raw-sys",
    "winapi", "windows-sys", "windows-targets", "windows", "winreg",
    "schannel", "security-framework", "security-framework-sys",
    "core-foundation", "core-foundation-sys", "objc", "objc2",
    "dirs", "dirs-sys", "directories", "directories-next", "which",
    "home", "xdg", "fs2", "filetime", "pathdiff", "camino", "normpath",
    "same-file", "walkdir", "ignore", "glob", "globset", "tempfile",
    "memmap2", "mmap", "sysinfo", "ctrlc", "signal-hook",
    "signal-hook-registry",
    # Compression, encoding, hashing primitives
    "flate2", "miniz_oxide", "adler", "adler2", "zstd", "zstd-safe",
    "zstd-sys", "brotli", "brotli-decompressor", "lz4", "lz4-sys",
    "xz2", "bzip2", "snap", "tar", "zip", "crc32fast", "base64", "hex",
    "digest", "sha1", "sha2", "md5", "hmac", "aead", "aes", "aes-gcm",
    "chacha20", "chacha20poly1305", "subtle", "zeroize",
    "constant_time_eq", "argon2", "bcrypt", "scrypt", "pbkdf2",
    "ed25519-dalek", "curve25519-dalek", "x25519-dalek", "rsa",
    "ecdsa", "k256", "p256", "elliptic-curve", "signature",
    "rand_core", "rand_chacha", "rand_pcg", "rand_xorshift",
    "rand", "rand_distr", "rand_hc", "rand_isaac", "rand_xoshiro",
    # Serialization and parsing
    "toml", "toml_edit", "toml_datetime", "serde_spanned", "serde_derive", "winnow",
    "nom", "pest", "pest_derive", "combine", "bincode", "postcard",
    "rmp", "rmp-serde", "ciborium", "serde_cbor", "csv", "csv-core",
    "quick-xml", "xml-rs", "roxmltree",
    # HTTP, networking, async plumbing
    "http", "http-body", "http-body-util", "httparse", "h2", "hpack",
    "httpdate", "percent-encoding", "form_urlencoded", "url", "idna",
    "unicode-bidi", "unicode-normalization", "unicode-segmentation",
    "unicode-width", "unicode-xid", "unicode-ident", "ipnet",
    "socket2", "mio", "slab", "tower", "tower-service", "tower-layer",
    "futures", "futures-core", "futures-util", "futures-io",
    "futures-channel", "futures-executor", "futures-task",
    "futures-sink", "futures-macro", "pin-project", "pin-project-lite",
    "pin-utils", "async-trait", "async-stream", "async-channel",
    "async-lock", "async-task", "event-listener", "polling",
    "parking_lot", "parking_lot_core", "lock_api", "spin", "scopeguard",
    "arc-swap",
    # Concurrency, parallelism, timing, regex internals
    "crossbeam", "crossbeam-channel", "crossbeam-deque", "crossbeam-epoch",
    "crossbeam-queue", "crossbeam-utils", "rayon", "rayon-core",
    "chrono", "chrono-tz", "time", "time-core", "time-macros",
    "regex-automata", "regex-syntax",
    # Tokio / Hyper / Axum / Tower component crates (the branded parents
    # such as Tokio, Hyper, Axum and Tower stay visible on their own)
    "tokio-util", "tokio-stream", "tokio-test", "tokio-macros",
    "tokio-rustls", "tokio-native-tls", "tokio-tungstenite",
    "hyper-util", "hyper-rustls", "hyper-tls", "hyper-timeout",
    "tower-http", "axum-core", "axum-macros",
    # Logging, testing, build tooling
    "log", "env_logger", "pretty_env_logger", "fern", "slog", "slog-term",
    "slog-async", "log4rs", "simplelog", "flexi_logger", "criterion-plot",
    "proptest", "quickcheck", "mockall", "rstest", "insta", "assert_cmd",
    "predicates", "assert_fs", "test-case", "serial_test", "temp-env",
    "cc", "pkg-config", "bindgen", "autocfg", "version_check",
    "rustc_version", "cargo_metadata", "cargo-platform", "cfg_aliases",
    # Terminal and CLI plumbing
    "anstream", "anstyle", "anstyle-parse", "anstyle-query",
    "colorchoice", "is-terminal", "is_terminal_polyfill",
    "terminal_size", "atty", "termcolor", "term", "console",
    "dialoguer", "indicatif", "owo-colors", "colored", "nu-ansi-term",
    "supports-color", "supports-hyperlinks", "supports-unicode",
    "textwrap", "unicode-linebreak", "crossterm", "yansi",
    "clap_derive", "clap_builder", "clap_lex",
    # Brandless helpers seen in real dependency trees
    "open", "similar", "sqlparser", "syntect", "shell-words",
    "schemars", "schemars_derive",
    "sqlx-core", "sqlx-macros", "sqlx-postgres", "sqlx-sqlite",
    "diesel_derives", "diesel_migrations",
    # Brandless low-level crates from earlier scans
    "extractor", "pdf_core", "serialize_macro", "serialize_macro_traits",
    "simple_asn1", "zkpdf-lib",
}




NOISE_GO = {
    # Go toolchain and golang.org/x/* (no standalone product brands)
    "golang.org/x/benchmarks", "golang.org/x/blog", "golang.org/x/build",
    "golang.org/x/crypto", "golang.org/x/exp", "golang.org/x/image",
    "golang.org/x/lint", "golang.org/x/mobile", "golang.org/x/mod",
    "golang.org/x/net", "golang.org/x/oauth2", "golang.org/x/perf",
    "golang.org/x/pkgsite", "golang.org/x/playground",
    "golang.org/x/review", "golang.org/x/scratch", "golang.org/x/sync",
    "golang.org/x/sys", "golang.org/x/telemetry", "golang.org/x/term",
    "golang.org/x/text", "golang.org/x/time", "golang.org/x/tools",
    "golang.org/x/tour", "golang.org/x/vuln", "golang.org/x/website",
    "golang.org/x/xerrors",
    # Cleaned names for the same x/* modules
    "benchmarks", "blog", "build", "crypto", "exp", "image", "lint",
    "mobile", "mod", "net", "oauth2", "perf", "pkgsite", "playground",
    "review", "scratch", "sync", "sys", "telemetry", "term", "text",
    "time", "tools", "tour", "vuln", "website", "xerrors",
    # github.com/golang/* plumbing (protobuf stays visible)
    "github.com/golang/appengine", "github.com/golang/benchmarks",
    "github.com/golang/blog", "github.com/golang/build",
    "github.com/golang/crypto", "github.com/golang/exp",
    "github.com/golang/freetype", "github.com/golang/geo",
    "github.com/golang/glog", "github.com/golang/groupcache",
    "github.com/golang/image", "github.com/golang/lint",
    "github.com/golang/mobile", "github.com/golang/mock",
    "github.com/golang/mod", "github.com/golang/net",
    "github.com/golang/oauth2", "github.com/golang/perf",
    "github.com/golang/pkgsite", "github.com/golang/playground",
    "github.com/golang/review", "github.com/golang/scratch",
    "github.com/golang/snappy", "github.com/golang/sync",
    "github.com/golang/sys", "github.com/golang/telemetry",
    "github.com/golang/term", "github.com/golang/text",
    "github.com/golang/time", "github.com/golang/tools",
    "github.com/golang/tour", "github.com/golang/vuln",
    "github.com/golang/website", "github.com/golang/xerrors",
    # Testing, assertion, mocks, coverage
    "assert", "require", "mock", "suite", "ginkgo", "gomega",
    "go-spew", "go-difflib", "objx", "go-cmp", "go-testdeep",
    "quicktest", "goconvey", "gotest", "check.v1", "mockery", "gosec",
    "golangci-lint", "staticcheck", "gofumpt", "go-junit-report",
    "go2xunit", "gocov", "richgo", "go-internal", "deep", "pretty",
    "github.com/stretchr/testify/assert",
    "github.com/stretchr/testify/require",
    "github.com/stretchr/testify/mock",
    "github.com/stretchr/testify/suite",
    "github.com/stretchr/objx", "github.com/davecgh/go-spew",
    "github.com/pmezard/go-difflib", "github.com/google/go-cmp",
    "github.com/go-test/deep", "github.com/maxatome/go-testdeep",
    "gotest.tools", "gotest.tools/v3", "github.com/frankban/quicktest",
    "github.com/smartystreets/goconvey", "gopkg.in/check.v1",
    "github.com/kr/pretty", "github.com/kr/text", "github.com/kr/pty",
    "github.com/rogpeppe/go-internal", "github.com/vektra/mockery",
    "github.com/vektra/mockery/v2", "github.com/securego/gosec",
    "github.com/securego/gosec/v2", "github.com/golangci/golangci-lint",
    "github.com/golangci/plugin-module-register", "honnef.co/go/tools",
    "mvdan.cc/gofumpt", "github.com/jstemmer/go-junit-report",
    "github.com/tebeka/go2xunit", "github.com/axw/gocov",
    "github.com/kyoh86/richgo", "github.com/rakyll/gotest",
    # CLI, terminal, and shell plumbing
    "isatty", "colorable", "runewidth", "localereader", "shellwords",
    "shellquote", "tty", "color", "termenv", "ansi", "cancelreader",
    "colorful", "uniseg", "osc52", "coninput", "clipboard", "pty",
    "terminfo", "mousetrap", "pflag", "cli", "flags", "repr",
    "qstring", "tint", "participle", "kong-toml",
    "go-shellquote",
    "github.com/mattn/go-isatty", "github.com/mattn/go-colorable",
    "github.com/mattn/go-runewidth", "github.com/mattn/go-localereader",
    "github.com/mattn/go-shellwords", "github.com/mattn/go-tty",
    "github.com/fatih/color", "github.com/gookit/color",
    "github.com/muesli/termenv", "github.com/muesli/ansi",
    "github.com/muesli/cancelreader",
    "github.com/lucasb-eyer/go-colorful", "github.com/rivo/uniseg",
    "github.com/aymanbagabas/go-osc52/v2",
    "github.com/erikgeiser/coninput", "github.com/charmbracelet/x/ansi",
    "github.com/charmbracelet/x/term", "github.com/charmbracelet/x/windows",
    "github.com/charmbracelet/x/input", "github.com/atotto/clipboard",
    "github.com/creack/pty", "github.com/xo/terminfo",
    "github.com/inconshreveable/mousetrap", "github.com/spf13/pflag",
    "github.com/urfave/cli", "github.com/urfave/cli/v2",
    "github.com/jessevdk/go-flags", "github.com/alecthomas/kong-toml",
    "github.com/kballard/go-shellquote",
    "github.com/alecthomas/participle/v2", "github.com/alecthomas/repr",
    "github.com/alecthomas/errors", "github.com/alecthomas/types",
    "github.com/alecthomas/zero", "github.com/dyninc/qstring",
    "github.com/lmittmann/tint",
    # Config, serialization, validation
    "toml", "yaml", "json", "jsoniter", "sonic", "easyjson", "msgpack",
    "codec", "gjson", "sjson", "fastjson", "jsonparser", "gabs",
    "jsonpath", "gojsonschema", "jsonschema", "validator",
    "govalidator", "mapstructure", "copystructure", "mergo", "semver",
    "multierror", "errors",
    "github.com/pelletier/go-toml", "github.com/pelletier/go-toml/v2",
    "github.com/BurntSushi/toml", "github.com/naoina/toml",
    "gopkg.in/yaml.v2", "gopkg.in/yaml.v3", "go.yaml.in/yaml/v3",
    "github.com/ghodss/yaml", "sigs.k8s.io/yaml",
    "github.com/json-iterator/go", "github.com/goccy/go-json",
    "github.com/bytedance/sonic", "github.com/mailru/easyjson",
    "github.com/segmentio/encoding", "github.com/ugorji/go",
    "github.com/ugorji/go/codec", "github.com/vmihailenco/msgpack",
    "github.com/vmihailenco/msgpack/v5", "github.com/tidwall/gjson",
    "github.com/tidwall/sjson", "github.com/tidwall/match",
    "github.com/tidwall/pretty", "github.com/tidwall/btree",
    "github.com/valyala/fastjson", "github.com/buger/jsonparser",
    "github.com/Jeffail/gabs", "github.com/PaesslerAG/jsonpath",
    "github.com/oliveagle/jsonpath", "github.com/xeipuuv/gojsonschema",
    "github.com/santhosh-tekuri/jsonschema",
    "github.com/qri-io/jsonschema", "github.com/go-playground/validator",
    "github.com/asaskevich/govalidator",
    "github.com/go-ozzo/ozzo-validation", "github.com/gookit/validate",
    "github.com/mitchellh/mapstructure", "github.com/mitchellh/copystructure",
    "github.com/imdario/mergo", "github.com/hashicorp/go-version",
    "github.com/Masterminds/semver", "github.com/blang/semver",
    "github.com/coreos/go-semver", "github.com/hashicorp/go-multierror",
    "github.com/uber-go/multierr", "github.com/pkg/errors",
    "github.com/go-errors/errors", "github.com/cockroachdb/errors",
    # Logging plumbing (Zap, Logrus, Zerolog and Charm log stay visible)
    "hclog", "go-hclog", "go-logfmt", "logfmt", "log15",
    "github.com/hashicorp/go-hclog",
    "github.com/go-logfmt/logfmt", "github.com/inconshreveable/log15",
    "github.com/go-kit/log", "github.com/google/logger",
    # Caching, IDs, numbers, data structures
    "go-cache", "golang-lru", "lru", "gcache", "bigcache", "freecache",
    "groupcache", "xxhash", "farm", "murmur3", "xxh3", "cpuid",
    "crc32", "uuid", "xid", "ulid", "ksuid", "nanoid", "shortid",
    "snowflake", "typeid", "decimal", "apd", "humanize", "cast",
    "accounting", "go-ttlmap", "btree", "gods", "golang-set",
    "go-set", "generic", "lo", "mo", "orderedmap", "go-ordered-map",
    "github.com/patrickmn/go-cache", "github.com/hashicorp/golang-lru",
    "github.com/hashicorp/golang-lru/v2", "github.com/bluele/gcache",
    "github.com/allegro/bigcache", "github.com/allegro/bigcache/v2",
    "github.com/coocood/freecache", "github.com/golang/groupcache",
    "github.com/cespare/xxhash", "github.com/cespare/xxhash/v2",
    "github.com/OneOfOne/xxhash", "github.com/dgryski/go-farm",
    "github.com/spaolacci/murmur3", "github.com/twmb/murmur3",
    "github.com/zeebo/xxh3", "github.com/klauspost/cpuid",
    "github.com/klauspost/cpuid/v2", "github.com/klauspost/crc32",
    "github.com/google/uuid", "github.com/gofrs/uuid",
    "github.com/gofrs/uuid/v5", "github.com/satori/go.uuid",
    "github.com/rs/xid", "github.com/oklog/ulid", "github.com/oklog/ulid/v2",
    "github.com/segmentio/ksuid", "github.com/teris-io/shortid",
    "github.com/matoous/go-nanoid", "github.com/matoous/go-nanoid/v2",
    "github.com/sony/sonyflake", "github.com/bwmarrin/snowflake",
    "go.jetify.com/typeid/v2", "github.com/shopspring/decimal",
    "github.com/govalues/decimal", "github.com/cockroachdb/apd",
    "github.com/cockroachdb/apd/v3", "github.com/ericlagergren/decimal",
    "github.com/dustin/go-humanize", "github.com/leekchan/accounting",
    "github.com/spf13/cast", "github.com/mercari/go-ttlmap",
    "github.com/google/btree", "github.com/tidwall/btree",
    "github.com/emirpasic/gods", "github.com/deckarep/golang-set",
    "github.com/hashicorp/go-set", "github.com/zyedidia/generic",
    "github.com/samber/lo", "github.com/samber/mo",
    "github.com/elliotchance/orderedmap",
    "github.com/wk8/go-ordered-map", "github.com/iancoleman/orderedmap",
    # Concurrency and worker plumbing
    "errgroup", "semaphore", "singleflight", "atomic", "multierr",
    "automaxprocs", "goleak", "ratelimit", "conc", "ants", "workerpool",
    "pond", "tunny", "bytebufferpool", "bpool", "semgroup",
    "golang.org/x/sync/errgroup", "golang.org/x/sync/semaphore",
    "golang.org/x/sync/singleflight", "go.uber.org/atomic",
    "go.uber.org/multierr", "go.uber.org/automaxprocs",
    "go.uber.org/goleak", "go.uber.org/ratelimit",
    "github.com/sourcegraph/conc", "github.com/panjf2000/ants",
    "github.com/panjf2000/ants/v2", "github.com/gammazero/workerpool",
    "github.com/alitto/pond", "github.com/alitto/pond/v2",
    "github.com/Jeffail/tunny", "github.com/valyala/bytebufferpool",
    "github.com/oxtoacart/bpool", "github.com/fatih/semgroup",
    # OS, system, and process plumbing
    "gopsutil", "osstat", "procfs", "winio", "go-ole", "plan9stats",
    "perfstat", "sysconf", "numcpus", "wmi", "m1cpu", "libc",
    "mathutil", "memory", "strftime", "go-strftime", "bigfft",
    "edwards25519", "pprof",
    "github.com/google/pprof",
    "google.golang.org/genproto",
    "google.golang.org/genproto/googleapis/api",
    "genproto", "googleapis",
    "github.com/shirou/gopsutil", "github.com/shirou/gopsutil/v3",
    "github.com/shirou/gopsutil/v4", "github.com/mackerelio/go-osstat",
    "github.com/prometheus/procfs", "github.com/Microsoft/go-winio",
    "github.com/go-ole/go-ole", "github.com/lufia/plan9stats",
    "github.com/power-devops/perfstat",
    "github.com/tklauser/go-sysconf", "github.com/tklauser/numcpus",
    "github.com/yusufpapurcu/wmi", "github.com/shoenig/go-m1cpu",
    "modernc.org/libc", "modernc.org/mathutil", "modernc.org/memory",
    "github.com/ncruces/go-strftime",
    "github.com/remyoudompheng/bigfft", "filippo.io/edwards25519",
    # pgx / database driver internals (pgx and the database brands stay)
    "pgpassfile", "pgservicefile", "puddle", "pgerrcode",
    "github.com/jackc/pgpassfile", "github.com/jackc/pgservicefile",
    "github.com/jackc/puddle/v2", "github.com/jackc/pgerrcode",
    # HTTP middleware and routing plumbing
    "alice", "cors", "handlers", "httplog", "render", "middleware",
    "httprouter", "negroni", "goji", "httptreemux", "pat",
    "github.com/justinas/alice", "github.com/rs/cors",
    "github.com/gorilla/handlers", "github.com/go-chi/cors",
    "github.com/go-chi/httplog", "github.com/go-chi/render",
    "github.com/go-chi/middleware", "github.com/julienschmidt/httprouter",
    "github.com/urfave/negroni", "github.com/codegangsta/negroni",
    "github.com/zenazn/goji", "github.com/dimfeld/httptreemux",
    "github.com/dimfeld/httptreemux/v5", "github.com/bmizerany/pat",
    # Diff, JS/runtime helpers, low-level parsers
    "gotextdiff", "go-diff", "go-udiff", "diff", "sobek", "regexp2",
    "sourcemap", "intern", "memfs", "compress", "backoff", "retry-go",
    "go-retry", "go-retryablehttp",
    "github.com/hexops/gotextdiff", "github.com/sergi/go-diff",
    "github.com/aymanbagabas/go-udiff", "github.com/grafana/sobek",
    "github.com/dlclark/regexp2", "github.com/dlclark/regexp2/v2",
    "github.com/go-sourcemap/sourcemap", "github.com/josharian/intern",
    "github.com/psanford/memfs", "github.com/klauspost/compress",
    "github.com/jpillora/backoff", "github.com/cenkalti/backoff",
    "github.com/cenkalti/backoff/v4", "github.com/avast/retry-go",
    "github.com/avast/retry-go/v4", "github.com/sethvargo/go-retry",
    "github.com/hashicorp/go-retryablehttp",
    # OpenAPI generator internals (go-openapi itself stays visible)
    "github.com/go-openapi/spec", "github.com/go-openapi/jsonpointer",
    "github.com/go-openapi/jsonreference", "github.com/go-openapi/swag",
    "github.com/go-openapi/strfmt", "github.com/go-openapi/loads",
    "github.com/go-openapi/runtime", "github.com/go-openapi/errors",
    "github.com/go-openapi/validate",
    # Brandless terminal utilities from earlier scans
    "liner", "go-runewidth",
}




NOISE_KOTLIN = {
    "kotlin-stdlib", "kotlin-stdlib-jdk8", "kotlin-stdlib-jdk7", "kotlin-stdlib-common",
    "kotlin-reflect", "kotlin-test", "kotlin-test-junit", "kotlin-test-junit5",
    "spring-security-test", "spring-boot-starter-test", "reactor-test",
    # Test-only shims (branded frameworks such as JUnit/Kotest stay visible)
    "turbine", "assertk", "truth", "robolectric",
    "junit-platform-common", "junit-platform-engine",
    "junit-platform-runner", "androidx.test", "androidx.test.ext:junit",
    "androidx.test.espresso:espresso-core",
    # Annotation and build plumbing
    "annotations", "javax.annotation-api", "jakarta.annotation-api",
    "jsr305", "checker-qual", "error_prone_annotations",
    "j2objc-annotations", "failureaccess", "listenablefuture",
    # Low-level Android / JVM primitives
    "core-ktx", "androidx.core:core-ktx",
    "appcompat", "androidx.appcompat:appcompat",
    "constraintlayout", "androidx.constraintlayout:constraintlayout",
    "car-ui-lib", "car-app", "androidx.car.app:car-app",
    "poi", "poi-ooxml", "org.apache.poi:poi-ooxml",
    "ui","ui-graphics","lifecycle-runtime-ktx",
    "io", "com.itextpdf:io",
    "kernel", "com.itextpdf:kernel",
    "jackson-datatype-jsr310", "com.fasterxml.jackson.datatype:jackson-datatype-jsr310",
    "core-splashscreen", "androidx.core:core-splashscreen",
    # AndroidX internals (Android itself stays visible)
    "core", "annotation", "collection", "versionedparcelable",
    "savedstate", "startup-runtime", "tracing", "profileinstaller",
    "emoji2", "resourceinspection", "activity", "fragment",
    "lifecycle-common", "lifecycle-runtime", "lifecycle-viewmodel",
    "lifecycle-livedata", "lifecycle-service", "lifecycle-process",
    "navigation-common", "navigation-runtime", "navigation-fragment-ktx",
    "navigation-ui-ktx",
    # Common JVM utility plumbing
    "guava", "commons-lang3", "commons-io", "commons-codec",
    "commons-logging", "commons-collections4", "commons-compress",
    "commons-text", "commons-math3", "commons-cli", "commons-net",
    "commons-pool2", "commons-dbcp2", "httpcore",
    "httpcore5", "okio",
}





NOISE_PYTHON = {
    # Testing & mocking utilities
    "hypothesis", "tox", "nox", "factory-boy",
 "freezegun", "respx", "responses", "httpretty", "vcrpy",
    # Security checkers
    "cachetools",
    "bandit", "safety", "semgrep",
    # types-* stubs (catches all types-X packages)
    "types-requests", "types-setuptools", "types-redis", "types-pyyaml",
    "types-pillow", "types-boto", "types-stripe", "types-python-dateutil",
    # Build & packaging tools
    "typing-extensions", "setuptools", "wheel", "pip", "build",
    "poetry-core", "flit-core", "hatchling", "pdm-backend", "maturin",
    # Low-level transport & platform utilities
    "certifi", "charset-normalizer", "idna", "six", "cors", "cros",
    "greenlet", "sniffio", "anyio", "async-timeout", "iniconfig",
    "packaging", "platformdirs", "filelock", "multidict", "yarl",
    "frozenlist", "aiosignal", "attrs", "exceptiongroup",
    # Misc runtime noise
    ".idea",  # IDE artifact
    "click",  # CLI helper, rarely the "point" of a project
 "colorama",  # terminal styling
    "python-dotenv", "environs",  # env var loaders
    "tqdm",  # progress bars
    "h11", "httplib2", "oauthlib", "proto-plus", 
    "pyasn1", "pyasn1_modules", "pyparsing", "annotated-types", "annotated-doc",
    # Low-level serialization, parsing & type helpers
    "typing-inspection", "typing_extensions", "eval-type-backport", "tzdata", "pytz", "python-dateutil",
    "markupsafe", "jiter", "orjson", "ormsgpack", "flatbuffers", "fastavro",
    "jsonschema", "jsonschema-specifications", "jsonpointer", "jsonpatch", "dirtyjson",
    "tenacity", "backoff", "aiolimiter", "aiohappyeyeballs", "httptools", "hpack", "hyperframe",
    "humanfriendly", "coloredlogs", "click-didyoumean", "click-plugins", "click-repl",
    "billiard", "amqp", "kombu", "fsspec", "blobfile", "filetype", "smmap",
    "importlib-metadata", "importlib-resources", "email-validator", "uritemplate",
    "rpds-py", "xxhash", "zstandard", "cffi", "argon2-cffi", "argon2-cffi-bindings", "argon2", "pycparser", "pysocks", "PySocks", "tldextract", "python-whois", "ecdsa", "rsa", "distro", "pyyml", "defusedxml",
    "soupsieve", "dataclasses-json", "dataclasses_json", "durationpy",
    # Google transport & auth plumbing
    "google-auth", "google-auth-httplib2", "google-auth-oauthlib",
    "google-api-core", "googleapis-common-protos",
    # Brandless low-level Python utilities (failed-icon noise)
    "emoji", "wordcloud", "mdurl", "mmh3", "mpmath",
    "nest-asyncio", "overrides", "propcache", "pybase64", "pyproject_hooks",
    "pyreadline3", "py_rust_stemmers", "shellingham", "striprtf", "tabulate",
    "termcolor", "wcwidth", "websocket-client", "wrapt", "zipp", "typing-inspect",
    "pyaml", "s3transfer", "rich-toolkit", "tree-sitter-yaml",
    "eval_type_backport", "email_validator", "jmespath",
    "watchdog", "pynacl", "PyNaCl",
    # Low-level primitives & runtime utilities
    "hiredis", "more-itertools",
    "aiofiles", "pathspec", "rank-bm25", "rank_bm25",
    "psutil","mss","keyboard","uiautomation"
}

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
    "esbuild", "rollup", "webpack", "webpack-cli", "webpack-dev-server",
    "swc",                      # @swc/* → "swc" after clean
    "babel",                    # @babel/* → "babel" after clean
    "@babel/core", "@babel/preset-env", "@babel/preset-react", "@babel/preset-typescript",
    # CSS tooling & micro-utilities
    "autoprefixer",
    "clsx", "class-variance-authority", "tailwind-merge", "globals",
    "tw-animate-css", "fontsource-variable", "emotion",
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
}


NOISE_JAVA = {
    # Testing & mocking
    "testng", "mockito-core", "mockito-junit-jupiter", "mockito-inline",
    "assertj-core", "hamcrest", "hamcrest-core", "archunit",
    "truth", "awaitility", "jsonassert", "json-path", "xmlunit-core",
    # Spring dev / test
    "spring-boot-devtools", "spring-boot-starter-test", "spring-security-test",
    "spring-test", "spring-boot-maven-plugin", "spring-restdocs-mockmvc",
    # Build plugins
    "maven-compiler-plugin", "maven-surefire-plugin", "maven-jar-plugin",
    "maven-failsafe-plugin", "maven-resources-plugin", "maven-shade-plugin",
    # Logging (infrastructure, not a feature)
    "slf4j-api", "logback-classic", "logback-core",
    "log4j-api", "log4j-core", "log4j-slf4j-impl",
    "jul-to-slf4j", "logback-access", "kotlin-logging", "tinylog",
    # Bytecode manipulation and annotations
    "byte-buddy", "byte-buddy-agent", "cglib", "asm",
    "javax.annotation-api", "jakarta.annotation-api", "jsr305",
    "checker-qual", "error_prone_annotations", "j2objc-annotations",
    "failureaccess", "listenablefuture",
    # Test & runtime utilities
    "annotations-api", "javafaker", "reactor-test",
    # Jackson datatype/parameter-name shims (Jackson core stays visible)
    "jackson-datatype-jdk8", "jackson-datatype-jsr310",
    "jackson-module-parameter-names",
    # Low-level Android / JVM primitives
    "core-ktx", "androidx.core:core-ktx",
    "appcompat", "androidx.appcompat:appcompat",
    "constraintlayout", "androidx.constraintlayout:constraintlayout",
    "car-ui-lib", "car-app", "androidx.car.app:car-app",
    "poi", "poi-ooxml", "org.apache.poi:poi-ooxml",
    "io", "com.itextpdf:io",
    "kernel", "com.itextpdf:kernel",
    "jackson-datatype-jsr310", "com.fasterxml.jackson.datatype:jackson-datatype-jsr310",
    "core-splashscreen", "androidx.core:core-splashscreen",
    # Common JVM utility plumbing
    "guava", "commons-lang3", "commons-io", "commons-codec",
    "commons-logging", "commons-collections4", "commons-compress",
    "commons-text", "commons-math3", "commons-cli", "commons-net",
    "commons-pool2", "commons-dbcp2", "httpcore",
    "httpcore5", "okio",
}

NOISE_ACTIONS: set[str] = set()
