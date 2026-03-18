"""
Configuration module - Load and manage environment variables
"""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ===== CORE CONFIGURATION =====
DEBUG = os.getenv("ENVIRONMENT", "development") == "development"
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
PORT = int(os.getenv("PORT", "8000"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ===== OPENAI CONFIGURATION =====
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini")
OPENAI_TEMPERATURE = 0.7
OPENAI_MAX_TOKENS = 1500

# ===== CHROMA DB CONFIGURATION =====
CHROMA_DB_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")
CHROMA_CACHE_SIZE = int(os.getenv("CHROMA_CACHE_SIZE", "50"))

# ===== MEMORY OPTIMIZATION =====
MAX_SESSION_MESSAGES = int(os.getenv("MAX_SESSION_MESSAGES", "50"))

# ===== EXTERNAL API KEYS =====
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
AMADEUS_API_KEY = os.getenv("AMADEUS_API_KEY")
AMADEUS_API_SECRET = os.getenv("AMADEUS_API_SECRET")
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
EXCHANGERATE_API_KEY = os.getenv("EXCHANGERATE_API_KEY")

# ===== VALIDATION =====
def validate_config():
    """Validate required configuration"""
    if not OPENAI_API_KEY:
        raise RuntimeError("❌ ERROR: Missing OPENAI_API_KEY environment variable")
    return True
