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
    # Brandless Ruby plumbing & legacy utilities (from Dec 7 scan audit)
    "erubis", "eventmachine", "tilt", "addressable", "multi_json",
    "thin", "tzinfo", "connection_pool", "daemons", "debug_inspector",
    "domain_name", "unf", "unf_ext", "loofah", "binding_of_caller",
    "better_errors", "after_commit_action", "ast", "http_parser.rb", "moped",
}



NORM_RUBY = {
    "rails": "Ruby on Rails",
    "railties": "Ruby on Rails",
    "activerecord": "Ruby on Rails",
    "actionpack": "Ruby on Rails",
    "sinatra": "Sinatra",
    "hanami": "Hanami",
    "sidekiq": "Sidekiq",
    "resque": "Resque",
    "delayed_job": "Delayed Job",
    "rspec": "RSpec",
    "rspec-rails": "RSpec",
    "minitest": "Minitest",
    "capybara": "Capybara",
    "cucumber": "Cucumber",
    "puma": "Puma",
    "unicorn": "Unicorn",
    "passenger": "Passenger",
    "devise": "Devise",
    "cancancan": "CanCanCan",
    "pundit": "Pundit",
    "pg": "PostgreSQL",
    "mysql2": "MySQL",
    "sqlite3": "SQLite",
    "redis": "Redis",
    "faraday": "Faraday",
    "httparty": "HTTParty",
    "rubocop": "RuboCop",
}

