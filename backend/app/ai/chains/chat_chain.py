from pathlib import Path

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from app.ai.llm import llm

_prompt_path = Path(__file__).resolve().parent.parent / "prompts" / "basic_chat.txt"
_prompt_template = _prompt_path.read_text()

prompt = PromptTemplate(
    input_variables=["history", "human_input", "attachment_context"],
    template=_prompt_template,
)

chat_chain = prompt | llm | StrOutputParser()
