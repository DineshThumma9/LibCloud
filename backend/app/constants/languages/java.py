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
    "com.fasterxml.jackson.datatype:jackson-datatype-jsr310",
    "core-splashscreen", "androidx.core:core-splashscreen",
    # Common JVM utility plumbing
    "guava", "commons-lang3", "commons-io", "commons-codec",
    "commons-logging", "commons-collections4", "commons-compress",
    "commons-text", "commons-math3", "commons-cli", "commons-net",
    "commons-pool2", "commons-dbcp2", "httpcore",
    "httpcore5", "okio",
    # XML/BOM/generic artifact plumbing (from Spring Boot scan audit)
    "jaxb-api", "jaxb-impl", "jaxb-runtime", "javax.activation:activation", "activation",
    "jersey-bom", "org.glassfish.jersey:jersey-bom",
    "de.flapdoodle.embed.mongo", "de.flapdoodle.embed:de.flapdoodle.embed.mongo",
    "com.google.zxing:core", "com.packt:lib",
    # Kotlin stdlib/test leaks & JVM/Jakarta/AspectJ plumbing (from JVM 7-dev audit)
    "kotlin-stdlib", "kotlin-stdlib-jdk8", "kotlin-stdlib-jdk7", "kotlin-stdlib-common",
    "kotlin-reflect", "robolectric", "mockito-kotlin", "com.nhaarman.mockitokotlin2:mockito-kotlin",
    "hibernate-testing", "org.hibernate:hibernate-testing", "org.hibernate.orm:hibernate-testing",
    "aspectjweaver", "aspectjrt", "jakarta.activation-api", "jakarta.xml.bind-api",
    "jboss-transaction-api_1.1_spec", "javassist", "jooq-codegen-maven",
}



NORM_JAVA = {
    # Spring Boot subjects are extracted by clean_pkg before this lookup.
    "spring-kafka": "Apache Kafka",
    "kafka-clients": "Apache Kafka",
    # Spring (non-Boot) security / auth
    "spring-security-oauth2-jose": "OAuth2",
    # Databases & Drivers
    "postgresql": "PostgreSQL",
    "mysql-connector-j": "MySQL",
    "mysql-connector-java": "MySQL",
    "mongodb-driver-sync": "MongoDB",
    "mongodb-driver-reactivestreams": "MongoDB",
    "neo4j-java-driver": "Neo4j",
    "jedis": "Redis",
    "lettuce-core": "Redis",
    "redisson": "Redis",
    "h2": "H2 Database",
    "elasticsearch-rest-high-level-client": "Elasticsearch",
    "elasticsearch-java": "Elasticsearch",
    # OpenAPI / Swagger
    "springdoc-openapi-starter-webmvc-ui": "OpenAPI / Swagger",
    "springdoc-openapi-starter-webflux-ui": "OpenAPI / Swagger",
    "springdoc-openapi-ui": "OpenAPI / Swagger",
    "springfox-swagger2": "OpenAPI / Swagger",
    "springfox-boot-starter": "OpenAPI / Swagger",
    # JWT
    "jjwt": "JWT",
    "jjwt-api": "JWT",
    "jjwt-impl": "JWT",
    "jjwt-jackson": "JWT",
    "java-jwt": "JWT",
    # gRPC & Protobuf
    "grpc-protobuf": "gRPC",
    "grpc-netty-shaded": "gRPC",
    "grpc-spring-boot-starter": "gRPC",
    "grpc-stub": "gRPC",
    "protobuf-maven-plugin": "Google",
    "firebase-admin": "Google",
    # Spring extras
    "aws-cdk-lib": "AWS CDK",
    "aws-java-sdk": "AWS SDK",
    "ojdbc11": "Oracle",
    "sonar-maven-plugin": "SonarQube",
    # HTTP & serialisation
    "jackson-databind": "Jackson",
    "jackson-core": "Jackson",
    "jackson-module-kotlin": "Jackson",
    "gson": "Gson",
    "okhttp": "OkHttp",
    "httpclient": "Apache HttpClient",
    "httpclient5": "Apache HttpClient",
    # Mapping & Protobuf
    "mapstruct": "MapStruct",
    "mapstruct-processor": "MapStruct",
    "lombok": "Lombok",
    "lombok-mapstruct-binding": "Lombok",
    "protobuf-java": "Google",
    # Testing
    "junit": "JUnit",
    "junit-jupiter": "JUnit",
    "junit-jupiter-api": "JUnit",
    "junit-jupiter-engine": "JUnit",
    "junit-vintage-engine": "JUnit",
    "junit-platform-launcher": "JUnit",
    "rest-assured": "REST-Assured",
    # Android & Networking
    "volley": "Android",
    "android-sdk": "Android",
    "osmbonuspack": "OpenStreetMap",
    "osmdroid-android": "OpenStreetMap",
    "osmdroid": "OpenStreetMap",
    # Spring / R2DBC / Auth0 (from Spring Boot scan audit)
    "r2dbc-postgresql": "PostgreSQL",
    "auth0-spring-security-mvc": "Auth0",
    "jooq-core": "jOOQ",
}

