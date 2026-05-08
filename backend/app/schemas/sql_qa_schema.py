"""Pydantic schemas for NL-to-SQL Q&A endpoints."""
from typing import Optional

from pydantic import BaseModel


class SqlAskRequest(BaseModel):
    question: str


class SqlAskResponse(BaseModel):
    answer: str
    sql_query: str
    rows: list[dict]
    row_count: int
