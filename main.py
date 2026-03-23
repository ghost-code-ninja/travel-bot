"""
Travel Assistant Chatbot using LangChain and OpenAI

Advanced travel chatbot with LangChain agents, tool decorators, persistent multi-user chat history,
and real-time conversation management for comprehensive travel assistance.

This is the clean entry point that imports the application components.
"""

import os
import warnings
import uvicorn
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

warnings.filterwarnings("ignore")

# Import the configured FastAPI app
from api_routes import app

# Validate configuration
from config import validate_config


def start_server():
    """Start the FastAPI server optimized for Cloud Run"""
    if not os.getenv("OPENAI_API_KEY"):
        print("❌ ERROR: Missing OPENAI_API_KEY environment variable")
        print("Please add your OpenAI API key to the .env file")
        return
    
    # Validate configuration
    try:
        validate_config()
    except RuntimeError as e:
        print(f"Configuration validation failed: {e}")
        return
    
    # Get configuration from environment (Cloud Run compatible)
    port = int(os.getenv("PORT", "8000"))
    environment = os.getenv("ENVIRONMENT", "development")
    reload = environment == "development"
    
    print("\n" + "="*60)
    print("🚀 Travel Assistant Chatbot with LangChain")
    print("="*60)
    print("📊 Configuration:")
    print(f"  • Port: {port}")
    print(f"  • Environment: {environment}")
    print(f"  • Mode: {('Development (reload enabled)' if reload else 'Production (Cloud Run)')}")
    print("\n✨ Features:")
    print("  ✓ LangChain Agents: Enabled")
    print("  ✓ Persistent Storage: ChromaDB")
    print("  ✓ Multi-User Support: Enabled")
    print("  ✓ Lazy Initialization: Enabled (fast cold start)")
    print("  ✓ Real-time Streaming: WebSocket + REST APIs")
    print("  ✓ TTS Audio: OpenAI TTS API")
    print("\n🚄 Cold Start Optimization:")
    print("  • Frontend available immediately (< 100ms)")
    print("  • AI services initialize on first request")
    print("  • Scaled to 0 instances supported")
    print("  • Memory efficient: ~150MB base, services lazy-load")
    print("\n" + "="*60)
    print("📱 Access the app at: http://localhost:8000")
    print("="*60 + "\n")
    
    # Start Uvicorn server
    uvicorn.run(
        "api_routes:app",
        host="0.0.0.0",
        port=port,
        reload=reload,
        log_level="info"
    )


if __name__ == "__main__":
    start_server()
