from opik.integrations.langchain import OpikTracer
from config import OPIK_API_KEY, OPIK_PROJECT_NAME, OPIK_WORKSPACE

opik_tracer = OpikTracer(
    project_name=OPIK_PROJECT_NAME,
)
