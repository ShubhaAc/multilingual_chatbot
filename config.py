import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL")

OPIK_API_KEY = os.getenv("OPIK_API_KEY")
OPIK_PROJECT_NAME = os.getenv("OPIK_PROJECT_NAME")
OPIK_WORKSPACE = os.getenv("OPIK_WORKSPACE")