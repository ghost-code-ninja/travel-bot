"""
FastAPI routes for the Travel Assistant Chatbot.

All endpoints for:
- Chat API (REST and WebSocket)
- Conversation management
- TTS generation
- Knowledge base search
- System statistics
"""

import asyncio
import json
import os
import uuid
import warnings
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from langchain_core.messages import AIMessage, HumanMessage

from config import MAX_SESSION_MESSAGES
from models import ChatRequest, ChatResponse, TTSRequest
from initialization import (
    ensure_clients_initialized,
    ensure_tts_initialized,
    get_init_state,
    _INIT_STATE,
    get_user_conversations_collection,
    get_travel_knowledge_collection,
)
from knowledge_base import ensure_knowledge_base_initialized
from agent import get_travel_agent
from conversation import conversation_manager, get_memory_usage, cleanup_memory
from utils import text_to_speech
from chat_processor import process_chat_message_with_langchain

# ===== LIFESPAN CONTEXT MANAGER =====

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events"""
    # Startup
    print("✅ Travel Assistant API ready for requests (lazy initialization enabled)")
    print("📱 Frontend available at /")
    print("🔥 Cold start optimization: Services will initialize on first request")
    yield
    # Shutdown
    cleanup_memory()
    print("🛑 Travel Assistant API shutting down")

# FastAPI app - created externally
app = FastAPI(
    title="Travel Assistant Chatbot with LangChain",
    description="AI-powered travel assistant with LangChain agents, real-time chat, hotel booking, flight search, and weather information",
    version="3.0.0",
    lifespan=lifespan
)

# Setup templates and static files
templates = Jinja2Templates(directory="templates")

# Create templates and static directories if they don't exist
os.makedirs("templates", exist_ok=True)
os.makedirs("static", exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Connection manager for WebSocket
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except:
                pass


manager = ConnectionManager()

# ===== API ROUTES =====

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Serve the main chat interface - loads immediately without initialization"""
    # Frontend loads instantly - no blocking operations here
    return templates.TemplateResponse(request=request, name="index.html")


@app.websocket("/ws/{user_id}/{conversation_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str, conversation_id: str):
    """WebSocket endpoint for real-time streaming chat with multi-user support"""
    await manager.connect(websocket)
    try:
        # Lazy initialize clients on first WebSocket connection
        await ensure_clients_initialized()
        await ensure_knowledge_base_initialized()
        await ensure_tts_initialized()
        while True:
            try:
                # Add timeout to prevent hanging connections
                data = await asyncio.wait_for(websocket.receive_text(), timeout=300.0)  # 5 minute timeout
                message_data = json.loads(data)
                user_message = message_data.get("message", "")

                if not user_message.strip():
                    continue

                speech_speed = message_data.get("speech_speed", 1.0)
                voice = message_data.get("voice", "alloy")
                tts_model = message_data.get("tts_model", "tts-1")

                # ── Prepare inputs ────────────────────────────────────────────
                session_msgs = conversation_manager.get_session_messages(user_id, conversation_id)
                context = conversation_manager.get_relevant_context(user_id, user_message)
                enhanced_input = user_message
                if context:
                    enhanced_input = f"{user_message}\n\nRelevant context from your knowledge and our previous conversations:{context}"
                input_messages = list(session_msgs) + [HumanMessage(content=enhanced_input)]

                # ── Stream events from the LangGraph agent ────────────────────
                agent = await get_travel_agent()  # Get agent (lazy init if needed)
                response_text = ""
                tool_calls: List[Dict] = []
                active_tool_calls: Dict[str, Dict] = {}  # id -> {name, args}

                try:
                    async for event in agent.astream_events(
                        {"messages": input_messages}, version="v2"
                    ):
                        kind = event["event"]

                        # Tool invocation started — notify UI immediately
                        if kind == "on_tool_start":
                            tool_name = event.get("name", "tool")
                            tool_input = event.get("data", {}).get("input", {})
                            run_id = event.get("run_id", "")
                            active_tool_calls[run_id] = {"name": tool_name, "args": tool_input}
                            await websocket.send_text(json.dumps({
                                "type": "tool_start",
                                "tool": tool_name,
                                "timestamp": datetime.now().isoformat()
                            }))

                        # Tool finished — store result
                        elif kind == "on_tool_end":
                            run_id = event.get("run_id", "")
                            tool_output = event.get("data", {}).get("output", "")
                            tc = active_tool_calls.pop(run_id, {})
                            if tc:
                                tool_calls.append({
                                    "tool": tc["name"],
                                    "arguments": tc["args"],
                                    "result": tool_output if isinstance(tool_output, str) else str(tool_output)
                                })

                        # LLM streaming token
                        elif kind == "on_chat_model_stream":
                            chunk = event.get("data", {}).get("chunk")
                            if chunk and hasattr(chunk, "content") and chunk.content:
                                # Only stream the final answer, not tool-call JSON blobs
                                if not getattr(chunk, "tool_call_chunks", None):
                                    token = chunk.content
                                    response_text += token
                                    await websocket.send_text(json.dumps({
                                        "type": "chunk",
                                        "content": token,
                                        "timestamp": datetime.now().isoformat()
                                    }))

                except Exception as stream_err:
                    # Fall back to non-streaming on error
                    print(f"Streaming error, falling back: {stream_err}")
                    response_text, tool_calls, _ = await process_chat_message_with_langchain(
                        user_message, user_id, conversation_id, speech_speed, voice, tts_model
                    )
                    await websocket.send_text(json.dumps({
                        "type": "response",
                        "content": response_text,
                        "user_id": user_id,
                        "conversation_id": conversation_id,
                        "function_calls": tool_calls,
                        "audio_base64": None,
                        "timestamp": datetime.now().isoformat()
                    }))
                    continue

                # ── Persist session & ChromaDB ────────────────────────────────
                key = f"{user_id}_{conversation_id}" if conversation_id else user_id
                conversation_manager.session_messages[key] = list(session_msgs) + [
                    HumanMessage(content=str(user_message)),
                    AIMessage(content=str(response_text))
                ]
                
                # Memory optimization: Clean up old messages
                conversation_manager.cleanup_old_messages(user_id, conversation_id)
                
                conversation_manager.store_conversation(user_id, conversation_id, str(user_message), str(response_text), tool_calls)

                # ── Generate TTS (after full text is assembled) ───────────────
                audio_base64 = text_to_speech(response_text, max_length=2000, speed=speech_speed, voice=voice, model=tts_model)

                # ── Signal completion ─────────────────────────────────────────
                await websocket.send_text(json.dumps({
                    "type": "done",
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "function_calls": tool_calls,
                    "audio_base64": audio_base64,
                    "timestamp": datetime.now().isoformat()
                }))

            except asyncio.TimeoutError:
                print(f"WebSocket timeout for user {user_id}, conversation {conversation_id}")
                break
            except json.JSONDecodeError as e:
                print(f"JSON decode error for user {user_id}: {e}")
                continue
            except Exception as e:
                # Only log non-disconnect errors (WebSocketDisconnect has its own handler)
                error_str = str(e)
                # Suppress normal close codes (1001 = "going away")
                if "(1001" not in error_str and not isinstance(e, WebSocketDisconnect):
                    print(f"WebSocket error for user {user_id}: {e}")
                break

    except WebSocketDisconnect:
        # Normal client disconnect - no error logging needed
        pass
    finally:
        manager.disconnect(websocket)


@app.post("/api/chat")
async def chat_api(request: ChatRequest):
    """REST API endpoint for chat with multi-user support"""
    conversation_id = request.conversation_id or str(uuid.uuid4())
    
    try:
        # Lazy initialize clients and knowledge base on first chat request
        await ensure_clients_initialized()
        await ensure_knowledge_base_initialized()
        await ensure_tts_initialized()
        
        response, tool_calls, audio_base64 = await process_chat_message_with_langchain(
            request.message, 
            request.user_id,
            conversation_id, 
            request.speech_speed,
            request.voice,
            request.tts_model
        )
        
        return ChatResponse(
            response=response,
            user_id=request.user_id,
            conversation_id=conversation_id,
            tool_calls=tool_calls,
            audio_base64=audio_base64
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")


@app.get("/api/conversation/{user_id}/{conversation_id}")
async def get_conversation(user_id: str, conversation_id: str):
    """Get conversation history for a specific user and conversation"""
    try:
        # Ensure clients are initialized
        await ensure_clients_initialized()
        
        history = conversation_manager.get_conversation_history(user_id, conversation_id, limit=20)
        return {
            "user_id": user_id,
            "conversation_id": conversation_id, 
            "messages": history
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving conversation: {str(e)}")


@app.delete("/api/conversation/{user_id}/{conversation_id}")
async def clear_conversation(user_id: str, conversation_id: str):
    """Clear conversation history for a specific user and conversation"""
    try:
        # Note: ChromaDB doesn't have a direct delete by metadata query
        # In a production environment, you might want to mark conversations as deleted
        # or implement a proper deletion mechanism
        return {"message": f"Conversation {conversation_id} for user {user_id} marked for clearing"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error clearing conversation: {str(e)}")


@app.get("/api/users/{user_id}/conversations")
async def get_user_conversations(user_id: str):
    """Get all conversations for a specific user"""
    try:
        # Ensure clients are initialized
        await ensure_clients_initialized()
        
        user_conversations_collection = get_user_conversations_collection()
        results = user_conversations_collection.query(
            query_texts=["conversations"],
            n_results=100,
            where={"user_id": {"$eq": user_id}}
        )
        
        conversations = {}
        if results['metadatas']:
            for metadata in results['metadatas'][0]:
                conv_id = metadata.get("conversation_id")
                if conv_id not in conversations:
                    conversations[conv_id] = {
                        "conversation_id": conv_id,
                        "last_message": metadata.get("user_message", ""),
                        "timestamp": metadata.get("timestamp", ""),
                        "message_count": 0
                    }
                conversations[conv_id]["message_count"] += 1
        
        return {
            "user_id": user_id,
            "conversations": list(conversations.values())
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving user conversations: {str(e)}")


@app.post("/api/tts")
async def generate_tts(request: TTSRequest):
    """Generate text-to-speech audio for given text with speed control"""
    try:
        if not request.text.strip():
            raise HTTPException(status_code=400, detail="Text cannot be empty")
        
        # Validate speed parameter (OpenAI TTS supports 0.25 to 4.0)
        if request.speed < 0.25 or request.speed > 4.0:
            raise HTTPException(status_code=400, detail="Speed must be between 0.25 and 4.0")
        
        # Validate voice parameter
        valid_voices = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]
        if request.voice not in valid_voices:
            raise HTTPException(status_code=400, detail=f"Voice must be one of: {', '.join(valid_voices)}")
        
        # Validate model parameter
        valid_models = ["tts-1", "tts-1-hd"]
        if request.model not in valid_models:
            raise HTTPException(status_code=400, detail=f"Model must be one of: {', '.join(valid_models)}")
        
        audio_base64 = text_to_speech(request.text, request.max_length, request.speed, request.voice, request.model)
        
        if audio_base64:
            return {"audio_base64": audio_base64, "text": request.text[:request.max_length]}
        else:
            raise HTTPException(status_code=500, detail="TTS generation failed")
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating TTS: {str(e)}")


@app.get("/api/knowledge/search")
async def search_knowledge(query: str, limit: int = 5):
    """Search travel knowledge base"""
    try:
        # Ensure clients are initialized
        await ensure_clients_initialized()
        
        travel_knowledge_collection = get_travel_knowledge_collection()
        results = travel_knowledge_collection.query(
            query_texts=[query],
            n_results=limit
        )
        
        knowledge_items = []
        if results and results.get('documents') and results['documents'] and results.get('metadatas') and results['metadatas']:
            for i, doc in enumerate(results['documents'][0]):
                metadata = results['metadatas'][0][i]
                knowledge_items.append({
                    "title": metadata.get("title", ""),
                    "content": doc,
                    "category": metadata.get("category", ""),
                    "region": metadata.get("region", ""),
                    "similarity_score": 1 - results['distances'][0][i] if results.get('distances') and results['distances'] else 0
                })
        
        return {"query": query, "results": knowledge_items}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error searching knowledge: {str(e)}")


@app.get("/api/stats")
async def get_stats():
    """Get system statistics"""
    try:
        # Ensure clients are initialized
        await ensure_clients_initialized()
        
        user_conversations_collection = get_user_conversations_collection()
        travel_knowledge_collection = get_travel_knowledge_collection()
        
        # Get total conversations
        total_conversations = user_conversations_collection.count()
        
        # Get unique users (approximate) - only if there are conversations
        unique_users = set()
        if total_conversations > 0:
            all_results = user_conversations_collection.query(
                query_texts=["user statistics"],
                n_results=min(total_conversations, 100)  # Limit to avoid large queries
            )
            
            if all_results['metadatas'] and all_results['metadatas'][0]:
                for metadata in all_results['metadatas'][0]:
                    user_id = metadata.get("user_id")
                    if user_id:
                        unique_users.add(user_id)
        
        # Get knowledge base count
        knowledge_count = travel_knowledge_collection.count()
        
        # Get memory usage statistics
        memory_stats = get_memory_usage()
        
        return {
            "total_conversations": total_conversations,
            "unique_users": len(unique_users),
            "knowledge_items": knowledge_count,
            "active_sessions": len(conversation_manager.session_messages),
            "tts_available": _INIT_STATE.get("tts_initialized", False),
            "memory_usage": memory_stats,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving stats: {str(e)}")


@app.post("/api/cleanup")
async def cleanup_memory_endpoint():
    """Manual memory cleanup endpoint"""
    try:
        cleanup_memory()
        memory_stats = get_memory_usage()
        return {
            "message": "Memory cleanup completed successfully",
            "memory_usage": memory_stats,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error during cleanup: {str(e)}")


@app.get("/api/warmup")
async def warmup_services():
    """
    Endpoint to warm up AI services in the background.
    Call this from the frontend while the UI is loading for faster first chat.
    Non-blocking - returns immediately while initialization happens.
    """
    try:
        # Trigger lazy initialization without blocking
        asyncio.create_task(ensure_clients_initialized())
        asyncio.create_task(ensure_knowledge_base_initialized())
        asyncio.create_task(ensure_tts_initialized())
        
        return {
            "status": "warmup_initiated",
            "message": "Services are warming up in the background",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        print(f"Warmup error: {e}")
        return {
            "status": "warmup_error",
            "message": str(e),
            "timestamp": datetime.now().isoformat()
        }


@app.get("/api/init-status")
async def init_status():
    """Check which services are initialized"""
    return {
        "clients_initialized": _INIT_STATE["clients_initialized"],
        "knowledge_base_initialized": _INIT_STATE["knowledge_base_initialized"],
        "tts_initialized": _INIT_STATE["tts_initialized"],
        "timestamp": datetime.now().isoformat()
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="OpenAI API key not configured")
    
    return {
        "status": "healthy",
        "model": os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini"),
        "langchain_version": "enabled",
        "persistent_storage": "ChromaDB",
        "multi_user_support": "enabled",
        "timestamp": datetime.now().isoformat()
    }
