"""
Chat message processor using LangGraph agent with multi-user support.
"""

from typing import Dict, List, Optional, Tuple
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent import get_travel_agent
from conversation import conversation_manager
from utils import text_to_speech


async def process_chat_message_with_langchain(
    message: str,
    user_id: str,
    conversation_id: str,
    speech_speed: float = 1.0,
    voice: str = "alloy",
    tts_model: str = "tts-1"
) -> Tuple[str, List[Dict], Optional[str]]:
    """Process a chat message using LangGraph agent with persistent multi-user history"""
    
    try:
        # Get the travel agent (lazy init if needed)
        agent = await get_travel_agent()
        
        # Get session message history (seeded from ChromaDB on first access)
        session_msgs = conversation_manager.get_session_messages(user_id, conversation_id)

        # Optionally enrich input with relevant vector-DB context
        context = conversation_manager.get_relevant_context(user_id, message)
        enhanced_input = message
        if context:
            enhanced_input = f"{message}\n\nRelevant context from your knowledge and our previous conversations:{context}"

        # Build full message list: history + current turn
        input_messages = list(session_msgs) + [HumanMessage(content=enhanced_input)]

        # Invoke the shared LangGraph agent
        result = await agent.ainvoke({"messages": input_messages})
        result_messages: List = result["messages"]

        # The final response is the last AIMessage that has no pending tool calls
        response = ""
        for msg in reversed(result_messages):
            if isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
                response = msg.content
                break
        if not response:
            response = result_messages[-1].content

        # Extract tool call details from intermediate messages
        tool_calls = []
        for i, msg in enumerate(result_messages):
            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    tool_result = ""
                    for j in range(i + 1, len(result_messages)):
                        candidate = result_messages[j]
                        if isinstance(candidate, ToolMessage) and candidate.tool_call_id == tc["id"]:
                            tool_result = candidate.content
                            break
                    tool_calls.append({
                        "tool": tc["name"],
                        "arguments": tc["args"],
                        "result": tool_result
                    })

        # Update in-memory session history (only keep clean human/AI pairs)
        key = f"{user_id}_{conversation_id}" if conversation_id else user_id
        conversation_manager.session_messages[key] = list(session_msgs) + [
            HumanMessage(content=message),  # store original (without injected context)
            AIMessage(content=response)
        ]
        
        # Memory optimization: Clean up old messages
        conversation_manager.cleanup_old_messages(user_id, conversation_id)

        # Persist to ChromaDB
        conversation_manager.store_conversation(user_id, conversation_id, str(message), str(response), tool_calls)

        # Generate TTS audio
        audio_base64 = text_to_speech(str(response), max_length=2000, speed=speech_speed, voice=voice, model=tts_model)

        return str(response), tool_calls, audio_base64

    except Exception as e:
        error_message = f"I'm sorry, I encountered an error while processing your request: {str(e)}"
        conversation_manager.store_conversation(user_id, conversation_id, message, error_message, [])
        return error_message, [], None
