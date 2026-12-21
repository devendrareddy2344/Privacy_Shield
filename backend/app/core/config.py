"""Configuration is read locally. External processing is opt-in."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    provider: str = os.getenv("AI_PROVIDER", "mock")
    gemini_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    spacy_model: str = os.getenv("SPACY_MODEL", "en_core_web_sm")
    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    backend_host: str = os.getenv("BACKEND_HOST", "127.0.0.1")
    backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))
    aliases_file: str = os.getenv("PERSON_ALIASES_FILE", "")

