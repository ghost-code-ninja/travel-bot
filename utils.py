"""
Utility functions - TTS, memory management, cleanup
"""
import base64
import gc
import os
import psutil
from typing import Optional
from initialization import get_openai_tts_client, is_tts_available


def text_to_speech(text: str, max_length: int = 2000, speed: float = 1.0, 
                   voice: str = "alloy", model: str = "tts-1") -> Optional[str]:
    """Convert text to speech using OpenAI TTS API and return base64 encoded audio"""
    try:
        # Check if TTS is available (must have been initialized via ensure_tts_initialized)
        if not is_tts_available():
            print("❌ TTS not available - ensure_tts_initialized() was not called")
            return None
        
        try:
            openai_tts_client = get_openai_tts_client()
        except RuntimeError as e:
            print(f"❌ TTS error: {e}")
            return None

        # Truncate text if too long (max 2000 chars = ~30-40 seconds of speech)
        # OpenAI TTS API limit is 4096 chars, but 2000 is good for conversation
        if len(text) > max_length:
            text = text[:max_length] + "..."

        # Clamp speed to OpenAI TTS supported range (0.25 to 4.0)
        speed = max(0.25, min(4.0, speed))

        # Validate voice options
        valid_voices = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]
        if voice not in valid_voices:
            voice = "alloy"

        # Validate model options
        valid_models = ["tts-1", "tts-1-hd"]
        if model not in valid_models:
            model = "tts-1"

        # Call OpenAI TTS API
        response = openai_tts_client.audio.speech.create(
            model=model,
            voice=voice,
            input=text,
            speed=speed,
            response_format="mp3"
        )

        # Get audio data as bytes
        audio_data = response.content

        # Encode as base64
        audio_base64 = base64.b64encode(audio_data).decode('utf-8')

        return audio_base64

    except Exception as e:
        print(f"❌ TTS Error: {e}")
        return None


def get_memory_usage() -> dict:
    """Get current memory usage statistics"""
    try:
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()
        return {
            "rss_mb": round(memory_info.rss / 1024 / 1024, 2),
            "vms_mb": round(memory_info.vms / 1024 / 1024, 2),
            "percent": round(process.memory_percent(), 2)
        }
    except:
        return {"rss_mb": 0, "vms_mb": 0, "percent": 0}


def cleanup_memory(conversation_manager=None):
    """Force garbage collection and cleanup"""
    try:
        # Clear conversation manager cache periodically
        if conversation_manager and len(conversation_manager.session_messages) > 100:
            sorted_sessions = sorted(
                conversation_manager.session_messages.items(),
                key=lambda x: len(x[1]),
                reverse=True
            )
            conversation_manager.session_messages = dict(sorted_sessions[:50])

        # Force garbage collection
        gc.collect()

        # Log memory usage
        memory_stats = get_memory_usage()
        print(f"🧹 Memory cleanup completed. RSS: {memory_stats['rss_mb']}MB, Usage: {memory_stats['percent']}%")

    except Exception as e:
        print(f"Memory cleanup error: {e}")
