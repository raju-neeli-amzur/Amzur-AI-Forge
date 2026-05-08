"""NL-to-SQL Q&A service: generate SQL from natural language and execute safely."""
import re
import logging
from pathlib import Path

from sqlalchemy import create_engine, text, inspect

from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

from app.ai.llm import llm
from app.core.config import settings

logger = logging.getLogger(__name__)

# ── Allowed tables and blocked columns ────────────────────────
ALLOWED_TABLES = frozenset({
    "profiles",
    "chat_threads",
    "chat_messages",
    "chat_attachments",
})

BLOCKED_COLUMNS = frozenset({
    "hashed_password",
    "google_id",
})

# Tables that have a user_id foreign key (or id for profiles)
USER_OWNED_TABLES = frozenset({
    "chat_threads",
    "chat_messages",
    "chat_attachments",
})

# Keywords that must never appear in generated SQL (case-insensitive)
BLOCKED_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER)\b",
    re.IGNORECASE,
)

# ── Prompt templates ──────────────────────────────────────────
_prompts_dir = Path(__file__).resolve().parent.parent / "ai" / "prompts"

_sql_generate_template = PromptTemplate.from_file(
    str(_prompts_dir / "sql_generate.txt"),
)

_sql_answer_template = PromptTemplate.from_file(
    str(_prompts_dir / "sql_answer.txt"),
)

# LCEL chains
_sql_generate_chain = _sql_generate_template | llm | StrOutputParser()
_sql_answer_chain = _sql_answer_template | llm | StrOutputParser()


def _build_sync_db_url() -> str:
    """Convert async DATABASE_URL (asyncpg) to sync psycopg2 URL."""
    url = settings.DATABASE_URL
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    return url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")


def _get_sync_engine():
    """Create a disposable sync engine for SQL execution."""
    return create_engine(_build_sync_db_url(), pool_pre_ping=True)


def _get_schema_info() -> str:
    """Introspect allowed tables and return schema description."""
    engine = _get_sync_engine()
    inspector = inspect(engine)
    schema_parts = []

    for table_name in sorted(ALLOWED_TABLES):
        if not inspector.has_table(table_name):
            continue
        columns = inspector.get_columns(table_name)
        col_lines = []
        for col in columns:
            if col["name"] in BLOCKED_COLUMNS:
                continue
            nullable = "NULL" if col.get("nullable", True) else "NOT NULL"
            col_lines.append(f"    {col['name']} {col['type']} {nullable}")
        schema_parts.append(
            f"Table: {table_name}\n" + "\n".join(col_lines)
        )

    engine.dispose()
    return "\n\n".join(schema_parts)


def _validate_sql(sql: str) -> str:
    """Validate and sanitize generated SQL. Returns cleaned SQL or raises ValueError."""
    # Strip markdown code fences if the LLM wrapped it
    sql = sql.strip()
    if sql.startswith("```"):
        sql = re.sub(r"^```(?:sql)?\s*", "", sql)
        sql = re.sub(r"\s*```$", "", sql)
    sql = sql.strip().rstrip(";")

    # Must start with SELECT
    if not sql.upper().startswith("SELECT"):
        raise ValueError("Only SELECT queries are allowed.")

    # Block dangerous keywords
    if BLOCKED_KEYWORDS.search(sql):
        raise ValueError("Query contains blocked SQL keywords. Only SELECT is allowed.")

    # Block multiple statements (semicolons in the middle)
    if ";" in sql:
        raise ValueError("Multiple SQL statements are not allowed.")

    # Block blocked columns from being selected
    sql_upper = sql.upper()
    for col in BLOCKED_COLUMNS:
        if col.upper() in sql_upper:
            raise ValueError(f"Accessing column '{col}' is not allowed.")

    # Ensure LIMIT is present
    if "LIMIT" not in sql_upper:
        sql += " LIMIT 100"

    return sql


def _execute_sql(sql: str) -> list[dict]:
    """Execute a read-only SQL query and return rows as dicts."""
    engine = _get_sync_engine()
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            columns = list(result.keys())
            rows = [dict(zip(columns, row)) for row in result.fetchall()]
            return rows
    finally:
        engine.dispose()


async def ask_database(
    question: str,
    user_id: str,
    user_email: str,
) -> dict:
    """Full NL-to-SQL pipeline: generate SQL, validate, execute, summarize.

    Args:
        question: Natural language question from user.
        user_id: Authenticated user's UUID string.
        user_email: User email for LiteLLM cost tracking.

    Returns:
        dict with answer, sql_query, rows, row_count.
    """
    logger.info("SQL QA request: user=%s, question=%s", user_email, question[:100])

    # Step 1: Get schema info for allowed tables
    schema = _get_schema_info()

    # Step 2: Generate SQL via LLM
    raw_sql = await _sql_generate_chain.ainvoke(
        {"schema": schema, "user_id": user_id, "question": question},
        config={"metadata": {"user_email": user_email}},
    )

    # Step 3: Validate SQL
    validated_sql = _validate_sql(raw_sql)

    logger.info("Generated SQL: %s", validated_sql)

    # Step 4: Execute query
    try:
        rows = _execute_sql(validated_sql)
    except Exception as e:
        logger.error("SQL execution error: %s", str(e))
        raise RuntimeError(f"Query execution failed: {str(e)}")

    # Step 5: Convert rows for JSON serialization (handle UUIDs, datetimes)
    serializable_rows = []
    for row in rows:
        serializable_rows.append({k: str(v) if v is not None else None for k, v in row.items()})

    # Step 6: Generate natural language answer
    results_str = str(serializable_rows[:20])  # Limit context to first 20 rows
    if len(serializable_rows) > 20:
        results_str += f"\n... and {len(serializable_rows) - 20} more rows"

    answer = await _sql_answer_chain.ainvoke(
        {
            "question": question,
            "sql_query": validated_sql,
            "results": results_str,
        },
        config={"metadata": {"user_email": user_email}},
    )

    return {
        "answer": answer,
        "sql_query": validated_sql,
        "rows": serializable_rows,
        "row_count": len(serializable_rows),
    }
