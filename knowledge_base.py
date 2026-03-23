"""
Knowledge base initialization and management for travel information.
"""

import asyncio
from travel_knowledge_data import travel_knowledge
from initialization import (
    _INIT_STATE,
    ensure_clients_initialized,
    get_travel_knowledge_collection,
)


def initialize_knowledge_base():
    """Initialize the knowledge base with travel information (lazy init)"""
    travel_knowledge_collection = get_travel_knowledge_collection()
    
    if _INIT_STATE["knowledge_base_initialized"]:
        return
        
    try:
        # Ensure clients are initialized first (sync version)
        if not _INIT_STATE["clients_initialized"]:
            raise RuntimeError("Clients must be initialized first. Call ensure_clients_initialized()")
        
        # Check if knowledge base already has data
        existing_data = travel_knowledge_collection.count()
        if existing_data > 0:
            print(f"📚 Knowledge base already initialized with {existing_data} entries")
            _INIT_STATE["knowledge_base_initialized"] = True
            return
        
        print("📚 Initializing travel knowledge base...")
        
        # Add to knowledge base
        for idx, knowledge in enumerate(travel_knowledge):
            travel_knowledge_collection.add(
                documents=[knowledge["content"]],
                metadatas=[{
                    "title": knowledge["title"],
                    "category": knowledge["category"],
                    "region": knowledge["region"]
                }],
                ids=[f"knowledge_{idx}"]
            )
        
        _INIT_STATE["knowledge_base_initialized"] = True
        print(f"✅ Knowledge base initialized with {len(travel_knowledge)} entries")
        
    except Exception as e:
        print(f"❌ Error initializing knowledge base: {e}")


async def ensure_knowledge_base_initialized():
    """Async wrapper to ensure knowledge base is initialized"""
    # Ensure clients first
    await ensure_clients_initialized()
    
    if _INIT_STATE["knowledge_base_initialized"]:
        return
    
    async with _INIT_STATE["initialization_lock"]:
        if _INIT_STATE["knowledge_base_initialized"]:
            return
            
        # Run sync initialization in executor to avoid blocking
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, initialize_knowledge_base)
