import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load .env from project root
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from app.api.chat import router as chat_router
from app.api.auth import router as auth_router
from app.api.rag import router as rag_router
from app.api.sql_qa import router as sql_qa_router
from app.db.session import engine
from app.models.models import Base

app = FastAPI(title="AI Forge Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(rag_router)
app.include_router(sql_qa_router)


@app.on_event("startup")
async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@app.get("/")
def root():
    return {"message": "AI Forge Backend is running"}


@app.get("/health")
def health():
    return {"status": "ok"}
