from pydantic import BaseModel


class ChatRequest(BaseModel):
    user_query: str


class ChatResponse(BaseModel):
    user_query: str
    detected_language: str
    final_answer: str


class UploadResponse(BaseModel):
    file_id: str
    file_name: str
    content_type: str
    saved_path: str
    size_bytes: int
    image_type: str


class ImageAnalysisResponse(BaseModel):
    extracted_text: str


class MultimodalSupportResponse(BaseModel):
    saved_path: str
    extracted_text: str
    normalized_text: str
    ocr_engine: str | None
    issue_class: str
    response: str
    next_step: str
    escalation_required: bool
    confidence_score: float
    source: str
    top_candidate: dict | None = None


class SupportResponse(BaseModel):
    saved_path: str | None
    user_message: str | None
    extracted_text: str
    normalized_text: str
    ocr_engine: str | None
    issue_class: str
    response: str
    next_step: str
    escalation_required: bool
    confidence_score: float
    source: str


class ConversationSupportResponse(BaseModel):
    conversation_id: str
    response: str
    issue_class: str | None
    step_number: int | None
    step_id: str | None = None
    is_final: bool | None
    escalation_required: bool
    resolved: bool
    turn_decision: str
    planner_action: str | None = None
    planner_evidence: str | None = None
    attempt_count: int = 0
    awaiting_escalation: bool = False
    ocr_raw_text: str | None = None
    ocr_normalized_text: str | None = None
    ocr_engine: str | None = None