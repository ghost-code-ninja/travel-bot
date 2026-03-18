"""
Multi-user persistent conversation management using ChromaDB.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional
from langchain_core.messages import AIMessage, HumanMessage
import psutil
import gc

from config import MAX_SESSION_MESSAGES
from initialization import get_user_conversations_collection, get_travel_knowledge_collection


class PersistentMultiUserConversationManager:
    """Manage persistent conversations for multiple users using ChromaDB"""
    
    def __init__(self):
        self.session_messages: Dict[str, List] = {}  # key -> in-memory message history
    
    def get_session_messages(self, user_id: str, conversation_id: str) -> List:
        """Return the in-memory message list for this session, seeding from ChromaDB on first access."""
        key = f"{user_id}_{conversation_id}" if conversation_id else user_id
        if key not in self.session_messages:
            messages = []
            if conversation_id:
                history = self.get_conversation_history(user_id, conversation_id, limit=10)
                for msg in reversed(history):
                    if msg["role"] == "user":
                        messages.append(HumanMessage(content=msg["content"]))
                    elif msg["role"] == "assistant":
                        messages.append(AIMessage(content=msg["content"]))
            self.session_messages[key] = messages
        return self.session_messages[key]
    
    def cleanup_old_messages(self, user_id: str, conversation_id: str):
        """Memory optimization: Clean up old messages to prevent memory bloat"""
        key = f"{user_id}_{conversation_id}" if conversation_id else user_id
        if key in self.session_messages:
            messages = self.session_messages[key]
            if len(messages) > MAX_SESSION_MESSAGES:
                # Keep only the most recent messages
                self.session_messages[key] = messages[-MAX_SESSION_MESSAGES:]

    def store_conversation(self, user_id: str, conversation_id: str, user_message: str, ai_response: str, tool_calls: Optional[List[Dict]] = None):
        """Store conversation in ChromaDB for persistence"""
        try:
            user_conversations_collection = get_user_conversations_collection()
            conversation_text = f"User: {user_message}\nAssistant: {ai_response}"
            
            if tool_calls:
                tool_info = []
                for call in tool_calls:
                    tool_info.append(f"Tool: {call.get('tool', 'unknown')}")
                conversation_text += f"\nTools used: {', '.join(tool_info)}"
            
            entry_id = f"{user_id}_{conversation_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            user_conversations_collection.add(
                documents=[conversation_text],
                metadatas=[{
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "timestamp": datetime.now().isoformat(),
                    "user_message": user_message[:200],
                    "has_tool_calls": bool(tool_calls)
                }],
                ids=[entry_id]
            )
            
            print(f"📝 Stored conversation for user {user_id}: {entry_id}")
            
        except Exception as e:
            print(f"❌ Error storing conversation: {e}")
    
    def get_conversation_history(self, user_id: str, conversation_id: str, limit: int = 10) -> List[Dict]:
        """Retrieve conversation history for a user from ChromaDB"""
        try:
            user_conversations_collection = get_user_conversations_collection()
            results = user_conversations_collection.query(
                query_texts=["conversation history"],
                n_results=limit,
                where={
                    "$and": [
                        {"user_id": {"$eq": user_id}},
                        {"conversation_id": {"$eq": conversation_id}}
                    ]
                }
            )
            
            history = []
            if results and results.get('documents') and results['documents'] and results.get('metadatas') and results['metadatas']:
                for i, doc in enumerate(results['documents'][0]):
                    metadata = results['metadatas'][0][i]
                    # Parse back the user and assistant messages
                    lines = doc.split('\n')
                    if len(lines) >= 2:
                        user_msg = lines[0].replace("User: ", "")
                        ai_msg = lines[1].replace("Assistant: ", "")
                        
                        history.append({
                            "role": "user",
                            "content": user_msg,
                            "timestamp": metadata.get("timestamp", "")
                        })
                        history.append({
                            "role": "assistant", 
                            "content": ai_msg,
                            "timestamp": metadata.get("timestamp", "")
                        })
            
            # Sort by timestamp and return most recent first
            history.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
            return history[:limit*2]  # Each exchange has 2 messages
            
        except Exception as e:
            print(f"❌ Error retrieving conversation history: {e}")
            return []
    
    def get_relevant_context(self, user_id: str, query: str, limit: int = 3) -> str:
        """Get relevant conversation history and knowledge for context"""
        try:
            user_conversations_collection = get_user_conversations_collection()
            travel_knowledge_collection = get_travel_knowledge_collection()
            
            # Get relevant user conversations
            user_results = user_conversations_collection.query(
                query_texts=[query],
                n_results=limit,
                where={"user_id": {"$eq": user_id}}
            )
            
            # Get relevant travel knowledge
            knowledge_results = travel_knowledge_collection.query(
                query_texts=[query],
                n_results=limit
            )
            
            context = ""
            
            if user_results['documents'] and user_results['documents'][0]:
                context += "\n\n🧠 **Relevant Previous Conversations:**\n"
                for doc in user_results['documents'][0]:
                    context += f"- {doc[:200]}...\n"
            
            if knowledge_results['documents'] and knowledge_results['documents'][0]:
                context += "\n\n📚 **Relevant Travel Knowledge:**\n"
                for i, doc in enumerate(knowledge_results['documents'][0]):
                    metadata = knowledge_results['metadatas'][0][i]
                    title = metadata.get("title", "Travel Info")
                    context += f"- **{title}**: {doc[:150]}...\n"

            return context
            
        except Exception as e:
            print(f"❌ Error retrieving context: {e}")
            return ""


# Initialize global conversation manager with memory optimization
conversation_manager = PersistentMultiUserConversationManager()


def get_memory_usage():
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


def cleanup_memory():
    """Force garbage collection and cleanup"""
    try:
        # Remove old session messages
        if hasattr(conversation_manager, 'session_messages'):
            # Keep only recent conversations in memory
            if len(conversation_manager.session_messages) > 10:
                # Keep only 10 most recent conversations
                keys_to_delete = list(conversation_manager.session_messages.keys())[:-10]
                for key in keys_to_delete:
                    del conversation_manager.session_messages[key]
        
        gc.collect()
        memory_info = get_memory_usage()
        print(f"🧹 Memory cleanup complete. Current usage: {memory_info['rss_mb']} MB")
        return memory_info
    except Exception as e:
        print(f"❌ Error during memory cleanup: {e}")
        return get_memory_usage()
