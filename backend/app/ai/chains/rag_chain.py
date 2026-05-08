"""LCEL chain for RAG-based document Q&A."""
from pathlib import Path

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from app.ai.llm import llm

_prompt_path = Path(__file__).resolve().parent.parent / "prompts" / "rag_chat.txt"
_prompt_template = _prompt_path.read_text()

prompt = PromptTemplate(
    input_variables=["context", "history", "question"],
    template=_prompt_template,
)

rag_chain = prompt | llm | StrOutputParser()
