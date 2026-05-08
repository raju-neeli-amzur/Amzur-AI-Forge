"""SQL Q&A router: natural language to SQL endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.models import Profile
from app.schemas.sql_qa_schema import SqlAskRequest, SqlAskResponse
from app.services.sql_qa_service import ask_database

router = APIRouter(prefix="/api/sql", tags=["sql-qa"])


@router.post("/ask", response_model=SqlAskResponse)
async def sql_ask_endpoint(
    body: SqlAskRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Ask a natural language question about the database."""
    try:
        result = await ask_database(
            question=body.question,
            user_id=str(current_user.id),
            user_email=current_user.email,
        )
        return SqlAskResponse(**result)
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={"error": "bad_request", "message": str(e)},
        )
    except RuntimeError as e:
        raise HTTPException(
            status_code=502,
            detail={"error": "sql_error", "message": str(e)},
        )
