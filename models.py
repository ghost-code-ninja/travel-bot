"""
Pydantic models for API requests and responses
"""
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Chat message model"""
    role: str = Field(..., description="Message role: user, assistant, or system")
    content: str = Field(..., description="Message content")
    timestamp: datetime = Field(default_factory=datetime.now)


class ChatRequest(BaseModel):
    """Request model for chat API"""
    message: str = Field(..., description="User message")
    user_id: str = Field(..., description="User ID for multi-user support")
    conversation_id: Optional[str] = Field(None, description="Conversation ID for context")
    speech_speed: float = Field(1.0, description="Speech speed multiplier (0.25-4.0, default: 1.0)")
    voice: str = Field("alloy", description="Voice selection: alloy, echo, fable, onyx, nova, shimmer")
    tts_model: str = Field("tts-1", description="TTS model: tts-1 (fast) or tts-1-hd (high quality)")


class ChatResponse(BaseModel):
    """Response model for chat API"""
    response: str
    user_id: str
    conversation_id: str
    tool_calls: Optional[List[Dict]] = None
    audio_base64: Optional[str] = None


class TTSRequest(BaseModel):
    """Request model for TTS API"""
    text: str = Field(..., description="Text to convert to speech")
    speed: float = Field(1.0, description="Speech speed multiplier (0.25-4.0, default: 1.0)")
    max_length: int = Field(2000, description="Maximum text length (default: 2000)")
    voice: str = Field("alloy", description="Voice selection: alloy, echo, fable, onyx, nova, shimmer")
    model: str = Field("tts-1", description="TTS model: tts-1 (fast) or tts-1-hd (high quality)")
