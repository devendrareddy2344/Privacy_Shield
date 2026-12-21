"""Configuration is read locally. External processing is opt-in."""
import os
from dataclasses import dataclass
from pathlib import Path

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
    privacy_mode: str = os.getenv("PRIVACY_MODE", "adaptive")
    auto_propose: bool = os.getenv("PRIVACY_AUTO_PROPOSE", "false").lower() == "true"
    intelligence_file: str = os.getenv("PRIVACY_INTELLIGENCE_FILE", str(
        Path(__file__).resolve().parents[2] / ".local" / "intelligence.sqlite3"))
    admin_token: str = os.getenv("PRIVACY_ADMIN_TOKEN", "")

