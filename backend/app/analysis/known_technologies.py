"""Well-known frameworks, tools and databases, keyed by the package or image that names them.

A Maven entry may name a whole group, a Go entry leaves out a /vN suffix, and a Docker entry
uses the last part of the image name; technologies.py looks dependencies up the same way.
"""

from enum import StrEnum

from app.analysis.manifests.dependency import Ecosystem


class TechnologyCategory(StrEnum):
    LANGUAGE = "language"
    FRAMEWORK = "framework"
    LIBRARY = "library"
    TOOL = "tool"
    DATABASE = "database"


FRAMEWORK = TechnologyCategory.FRAMEWORK
TOOL = TechnologyCategory.TOOL
LANGUAGE = TechnologyCategory.LANGUAGE
DATABASE = TechnologyCategory.DATABASE

# A package or image missing here is recorded under its own name: a package as a library and an
# image as a tool.
KNOWN_TECHNOLOGIES: dict[tuple[Ecosystem, str], tuple[str, TechnologyCategory]] = {
    (Ecosystem.PYPI, "django"): ("Django", FRAMEWORK),
    (Ecosystem.PYPI, "fastapi"): ("FastAPI", FRAMEWORK),
    (Ecosystem.PYPI, "flask"): ("Flask", FRAMEWORK),
    (Ecosystem.PYPI, "streamlit"): ("Streamlit", FRAMEWORK),
    (Ecosystem.PYPI, "torch"): ("PyTorch", FRAMEWORK),
    (Ecosystem.PYPI, "tensorflow"): ("TensorFlow", FRAMEWORK),
    (Ecosystem.PYPI, "langchain"): ("LangChain", FRAMEWORK),
    (Ecosystem.PYPI, "langgraph"): ("LangGraph", FRAMEWORK),
    (Ecosystem.PYPI, "pytest"): ("pytest", TOOL),
    (Ecosystem.PYPI, "ruff"): ("Ruff", TOOL),
    (Ecosystem.PYPI, "mypy"): ("mypy", TOOL),
    (Ecosystem.PYPI, "alembic"): ("Alembic", TOOL),
    (Ecosystem.PYPI, "celery"): ("Celery", TOOL),
    (Ecosystem.NPM, "react"): ("React", FRAMEWORK),
    (Ecosystem.NPM, "next"): ("Next.js", FRAMEWORK),
    (Ecosystem.NPM, "vue"): ("Vue.js", FRAMEWORK),
    (Ecosystem.NPM, "@angular/core"): ("Angular", FRAMEWORK),
    (Ecosystem.NPM, "svelte"): ("Svelte", FRAMEWORK),
    (Ecosystem.NPM, "express"): ("Express", FRAMEWORK),
    (Ecosystem.NPM, "@nestjs/core"): ("NestJS", FRAMEWORK),
    (Ecosystem.NPM, "tailwindcss"): ("Tailwind CSS", FRAMEWORK),
    (Ecosystem.NPM, "typescript"): ("TypeScript", LANGUAGE),
    (Ecosystem.NPM, "eslint"): ("ESLint", TOOL),
    (Ecosystem.NPM, "prettier"): ("Prettier", TOOL),
    (Ecosystem.NPM, "jest"): ("Jest", TOOL),
    (Ecosystem.NPM, "vitest"): ("Vitest", TOOL),
    (Ecosystem.NPM, "vite"): ("Vite", TOOL),
    (Ecosystem.MAVEN, "org.springframework.boot"): ("Spring Boot", FRAMEWORK),
    (Ecosystem.MAVEN, "org.springframework"): ("Spring Framework", FRAMEWORK),
    (Ecosystem.MAVEN, "junit:junit"): ("JUnit", TOOL),
    (Ecosystem.MAVEN, "org.junit.jupiter"): ("JUnit", TOOL),
    (Ecosystem.GO, "github.com/gin-gonic/gin"): ("Gin", FRAMEWORK),
    (Ecosystem.GO, "github.com/labstack/echo"): ("Echo", FRAMEWORK),
    (Ecosystem.GO, "github.com/gofiber/fiber"): ("Fiber", FRAMEWORK),
    (Ecosystem.GO, "github.com/stretchr/testify"): ("Testify", TOOL),
    (Ecosystem.CARGO, "actix-web"): ("Actix Web", FRAMEWORK),
    (Ecosystem.CARGO, "axum"): ("Axum", FRAMEWORK),
    (Ecosystem.CARGO, "rocket"): ("Rocket", FRAMEWORK),
    (Ecosystem.DOCKER, "python"): ("Python", LANGUAGE),
    (Ecosystem.DOCKER, "golang"): ("Go", LANGUAGE),
    (Ecosystem.DOCKER, "openjdk"): ("Java", LANGUAGE),
    (Ecosystem.DOCKER, "eclipse-temurin"): ("Java", LANGUAGE),
    (Ecosystem.DOCKER, "rust"): ("Rust", LANGUAGE),
    (Ecosystem.DOCKER, "node"): ("Node.js", TOOL),
    (Ecosystem.DOCKER, "nginx"): ("nginx", TOOL),
    (Ecosystem.DOCKER, "rabbitmq"): ("RabbitMQ", TOOL),
    (Ecosystem.DOCKER, "kafka"): ("Apache Kafka", TOOL),
    (Ecosystem.DOCKER, "ollama"): ("Ollama", TOOL),
    (Ecosystem.DOCKER, "postgres"): ("PostgreSQL", DATABASE),
    (Ecosystem.DOCKER, "postgresql"): ("PostgreSQL", DATABASE),
    (Ecosystem.DOCKER, "mysql"): ("MySQL", DATABASE),
    (Ecosystem.DOCKER, "mariadb"): ("MariaDB", DATABASE),
    (Ecosystem.DOCKER, "mongo"): ("MongoDB", DATABASE),
    (Ecosystem.DOCKER, "redis"): ("Redis", DATABASE),
    (Ecosystem.DOCKER, "neo4j"): ("Neo4j", DATABASE),
    (Ecosystem.DOCKER, "qdrant"): ("Qdrant", DATABASE),
    (Ecosystem.DOCKER, "elasticsearch"): ("Elasticsearch", DATABASE),
}

# Client libraries that show which database a repository talks to.
DATABASE_OF_DRIVER: dict[tuple[Ecosystem, str], str] = {
    (Ecosystem.PYPI, "psycopg"): "PostgreSQL",
    (Ecosystem.PYPI, "psycopg2"): "PostgreSQL",
    (Ecosystem.PYPI, "psycopg2-binary"): "PostgreSQL",
    (Ecosystem.PYPI, "asyncpg"): "PostgreSQL",
    (Ecosystem.PYPI, "pymongo"): "MongoDB",
    (Ecosystem.PYPI, "motor"): "MongoDB",
    (Ecosystem.PYPI, "redis"): "Redis",
    (Ecosystem.PYPI, "pymysql"): "MySQL",
    (Ecosystem.PYPI, "mysqlclient"): "MySQL",
    (Ecosystem.PYPI, "neo4j"): "Neo4j",
    (Ecosystem.PYPI, "qdrant-client"): "Qdrant",
    (Ecosystem.PYPI, "elasticsearch"): "Elasticsearch",
    (Ecosystem.NPM, "pg"): "PostgreSQL",
    (Ecosystem.NPM, "mongodb"): "MongoDB",
    (Ecosystem.NPM, "mongoose"): "MongoDB",
    (Ecosystem.NPM, "redis"): "Redis",
    (Ecosystem.NPM, "ioredis"): "Redis",
    (Ecosystem.NPM, "mysql2"): "MySQL",
    (Ecosystem.NPM, "neo4j-driver"): "Neo4j",
    (Ecosystem.MAVEN, "org.postgresql:postgresql"): "PostgreSQL",
    (Ecosystem.MAVEN, "com.mysql:mysql-connector-j"): "MySQL",
    (Ecosystem.MAVEN, "org.mongodb"): "MongoDB",
    (Ecosystem.GO, "github.com/jackc/pgx"): "PostgreSQL",
    (Ecosystem.GO, "github.com/lib/pq"): "PostgreSQL",
    (Ecosystem.GO, "go.mongodb.org/mongo-driver"): "MongoDB",
    (Ecosystem.GO, "github.com/redis/go-redis"): "Redis",
    (Ecosystem.GO, "github.com/go-sql-driver/mysql"): "MySQL",
    (Ecosystem.CARGO, "tokio-postgres"): "PostgreSQL",
    (Ecosystem.CARGO, "mongodb"): "MongoDB",
    (Ecosystem.CARGO, "redis"): "Redis",
}
