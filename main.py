from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.models.schema import ChatRequest, ChatResponse
from src.graph import compiled_graph
from src.routes.upload import router as upload_router
from src.routes.analyze_image import router as analyze_image_router
from src.routes.multimodal_support import router as multimodal_support_router
from src.routes.support import router as support_router
from config import OCR_LANGS
from src.services.ocr_extraction import get_paddle_ocr
from src.services.session_store import ping as ping_redis
from src.routes.support_chat import router as support_chat_router


app = FastAPI(title="Multilingual Chatbot")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

#routes
app.include_router(multimodal_support_router)
app.include_router(analyze_image_router)
app.include_router(upload_router)
app.include_router(support_router)
app.include_router(support_chat_router)


@app.on_event("startup")
async def warm_up_ocr_engines()->None:
    for lang in OCR_LANGS:
        get_paddle_ocr(lang)


@app.on_event("startup")
async def warm_up_redis() -> None:

    await ping_redis()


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