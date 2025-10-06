from ..ai.gemini import Gemini
from .settings import get_settings

settings = get_settings()


def load_system_prompt() -> str:
    """Load system prompt from file"""
    try:
        with open("src/prompts/system_prompt.md", "r") as f:
            return f.read()
    except FileNotFoundError:
        print("⚠️  System prompt file not found, using default behavior")
        return None


def get_ai_platform() -> Gemini:
    """Create and configure AI platform instance"""
    system_prompt = load_system_prompt()
    return Gemini(api_key=settings.gemini_api_key, system_prompt=system_prompt)


# Global AI platform instance (initialized once)
ai_platform = get_ai_platform()
print(f"✅ AI Platform initialized with model: {settings.gemini_model}")
