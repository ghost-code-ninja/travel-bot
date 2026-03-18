"""
Lazy initialization system - Deferred loading of heavy services
"""
import asyncio
import os
import chromadb
from chromadb.utils import embedding_functions
from langchain_openai import ChatOpenAI
from openai import OpenAI
from config import (
    OPENAI_API_KEY, OPENAI_MODEL_NAME, OPENAI_TEMPERATURE, OPENAI_MAX_TOKENS,
    CHROMA_DB_PATH, CHROMA_CACHE_SIZE
)

# ===== GLOBAL STATE FOR LAZY LOADING =====
_INIT_STATE = {
    "clients_initialized": False,
    "knowledge_base_initialized": False,
    "tts_initialized": False,
    "initialization_lock": asyncio.Lock()
}

# Lazy-loaded global clients (None until initialized)
llm = None
openai_tts_client = None
chroma_client = None
openai_ef = None
user_conversations_collection = None
travel_knowledge_collection = None
TTS_AVAILABLE = False


async def ensure_clients_initialized():
    """Lazy initialize LLM and ChromaDB clients on first use"""
    global llm, openai_tts_client, chroma_client, openai_ef, user_conversations_collection, travel_knowledge_collection

    if _INIT_STATE["clients_initialized"]:
        return

    async with _INIT_STATE["initialization_lock"]:
        if _INIT_STATE["clients_initialized"]:
            return

        try:
            print("🚀 Initializing AI clients on first request...")

            # LangChain OpenAI Client Setup
            llm = ChatOpenAI(
                api_key=OPENAI_API_KEY,
                model=OPENAI_MODEL_NAME,
                temperature=OPENAI_TEMPERATURE,
                max_tokens=OPENAI_MAX_TOKENS
            )

            # OpenAI Client for TTS
            openai_tts_client = OpenAI(api_key=OPENAI_API_KEY)

            # ChromaDB Setup
            chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)

            # OpenAI embedding function
            openai_ef = embedding_functions.OpenAIEmbeddingFunction(
                api_key=OPENAI_API_KEY,
                model_name="text-embedding-3-small"
            )

            # Set cache size
            os.environ["CHROMA_CACHE_SIZE"] = str(CHROMA_CACHE_SIZE)

            # Create or get collections
            try:
                user_conversations_collection = chroma_client.create_collection(
                    name="user_conversations_v2",
                    embedding_function=openai_ef,  # type: ignore
                    metadata={"description": "Multi-user conversation history and preferences"}
                )
            except Exception:
                user_conversations_collection = chroma_client.get_collection(
                    name="user_conversations_v2",
                    embedding_function=openai_ef  # type: ignore
                )

            try:
                travel_knowledge_collection = chroma_client.create_collection(
                    name="travel_knowledge",
                    embedding_function=openai_ef,  # type: ignore
                    metadata={"description": "Travel knowledge base and recommendations"}
                )
            except Exception:
                travel_knowledge_collection = chroma_client.get_collection(
                    name="travel_knowledge",
                    embedding_function=openai_ef  # type: ignore
                )

            _INIT_STATE["clients_initialized"] = True
            print("✅ AI clients initialized")

        except Exception as e:
            print(f"❌ Error initializing clients: {e}")
            raise


async def ensure_tts_initialized():
    """Lazy initialize TTS on first use"""
    global TTS_AVAILABLE, openai_tts_client

    if _INIT_STATE["tts_initialized"]:
        return

    async with _INIT_STATE["initialization_lock"]:
        if _INIT_STATE["tts_initialized"]:
            return

        try:
            await ensure_clients_initialized()

            if not OPENAI_API_KEY:
                print("❌ OpenAI API key not found. TTS will be disabled.")
                TTS_AVAILABLE = False
            else:
                print("✅ OpenAI TTS initialized successfully")
                TTS_AVAILABLE = True
            _INIT_STATE["tts_initialized"] = True

        except Exception as e:
            print(f"❌ Error initializing OpenAI TTS: {e}")
            print("TTS functionality will be disabled")
            TTS_AVAILABLE = False
            _INIT_STATE["tts_initialized"] = True


def get_init_state():
    """Get current initialization state"""
    return {
        "clients_initialized": _INIT_STATE["clients_initialized"],
        "knowledge_base_initialized": _INIT_STATE["knowledge_base_initialized"],
        "tts_initialized": _INIT_STATE["tts_initialized"],
    }


def mark_knowledge_base_initialized():
    """Mark knowledge base as initialized"""
    _INIT_STATE["knowledge_base_initialized"] = True


def is_knowledge_base_initialized():
    """Check if knowledge base is initialized"""
    return _INIT_STATE["knowledge_base_initialized"]


def get_travel_knowledge_collection():
    """Get the travel knowledge collection"""
    global travel_knowledge_collection
    if travel_knowledge_collection is None:
        raise RuntimeError("Travel knowledge collection not initialized. Call ensure_clients_initialized() first.")
    return travel_knowledge_collection


def get_llm():
    """Get the LLM client"""
    global llm
    if llm is None:
        raise RuntimeError("LLM client not initialized. Call ensure_clients_initialized() first.")
    return llm


def get_chroma_client():
    """Get the ChromaDB client"""
    global chroma_client
    if chroma_client is None:
        raise RuntimeError("ChromaDB client not initialized. Call ensure_clients_initialized() first.")
    return chroma_client


def get_user_conversations_collection():
    """Get the user conversations collection"""
    global user_conversations_collection
    if user_conversations_collection is None:
        raise RuntimeError("User conversations collection not initialized. Call ensure_clients_initialized() first.")
    return user_conversations_collection


def get_openai_tts_client():
    """Get the OpenAI TTS client"""
    global openai_tts_client
    if openai_tts_client is None:
        raise RuntimeError("OpenAI TTS client not initialized. Call ensure_clients_initialized() first.")
    return openai_tts_client


def is_tts_available():
    """Check if TTS is available and initialized"""
    return _INIT_STATE["tts_initialized"]
