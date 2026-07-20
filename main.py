from fastapi import FastAPI
from src.models.schema import ChatRequest, ChatResponse
from src.graph import compiled_graph


app = FastAPI(title="Multilingual Chatbot")

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:

    # Initialize the state with the user query
    state = {
            "user_query": request.user_query,
            "detected_language": None,
            "english_search_query": None,
            "retrieved_documents": None,
            "final_answer": None,
            "error": None,
        }


    # Initialize the state with the user query
    result_state = await compiled_graph.ainvoke(state)

    # language detection and response generation
    return ChatResponse(
        user_query=result_state["user_query"],
        detected_language=result_state["detected_language"],
        final_answer=result_state["final_answer"],
    )