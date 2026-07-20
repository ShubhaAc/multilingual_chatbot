from pydantic import BaseModel

class ChatRequest(BaseModel):
    user_query: str

class ChatResponse(BaseModel):
    user_query: str
    detected_language: str
    final_answer: str