# TravelBot — AI Travel Assistant

A conversational AI travel agent built with **LangChain**, **OpenAI GPT-4o-mini**, and **FastAPI**. It handles real-time chat over WebSocket, calls external travel APIs via function calling, persists multi-turn context with vector embeddings (ChromaDB), and speaks responses back via OpenAI TTS.

---

## 🚀 Live Demo

**[https://travelbot-499244696913.asia-southeast1.run.app/](https://travelbot-499244696913.asia-southeast1.run.app/)**
![TravelBot Demo](docs/images/demo.png)
> **Note:** The demo runs on Google Cloud Run with **scale-to-zero** to stay within the free tier. If no one has used it recently, the first request will cold-start and may take up to **~30 seconds**.
---

## ✅ What I Set Out to Achieve

1. **Intelligent travel agent** — Not just a chat wrapper, but an agent that decides which tools to call (hotels, flights, weather, activities, currency) based on user intent.
2. **Persistent, context-aware memory** — Conversations are vectorized and stored in ChromaDB so the bot remembers details across a session (and can retrieve semantically similar past context).
3. **Real-time, responsive UI** — WebSocket-powered chat with auto-reconnection, markdown rendering, and a mobile-friendly interface.
4. **Cost-optimized production deployment** — Deployed to Google Cloud Run with scale-to-zero, free-tier secrets management, and memory-tuned containers.

---

## 🛠️ Tech Stack & Methods

| Layer | Technology |
|-------|------------|
| **Backend / API** | FastAPI, Python 3.11 |
| **AI Framework** | LangChain (agent executor, tool decorators, prompts), OpenAI SDK (GPT-4o-mini, text-embedding-3-small, TTS) |
| **Vector Memory** | ChromaDB with OpenAI embeddings for semantic conversation retrieval |
| **Frontend** | Vanilla JavaScript, WebSocket client, custom responsive CSS |
| **Travel Data** | RapidAPI (hotels), FlightAPI.io (flights), OpenWeatherMap, Foursquare, ExchangeRate-API |
| **Containerization** | Docker, Docker Compose |
| **Cloud Deployment** | Google Cloud Run (asia-southeast1), Artifact Registry, Cloud Build, Secret Manager |

**Key architectural choices:**
- **Function calling / tool use:** The agent dynamically selects from 6 LangChain tools (hotel search, flight search, weather, activities, currency, datetime) rather than relying on a single monolithic prompt.
- **Graceful degradation:** Every external API has a realistic mock-data fallback so the bot still responds usefully when APIs are rate-limited or keys are missing.
- **Memory limits for Cloud Run:** `MAX_SESSION_MESSAGES=50`, `CHROMA_CACHE_SIZE=50`, and single-worker Uvicorn to keep the container under 2 GB and cold-start fast.

---

## ⚡ Quick Start (Local)

```bash
# 1. Clone & enter directory
git clone https://github.com/Maswor/TravelBot.git
cd TravelBot

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Add your OPENAI_API_KEY (minimum). Optional: RapidAPI, FlightAPI.io, etc.

# 5. Run
python main.py
# Or: docker-compose up --build
```

Visit [http://localhost:8000](http://localhost:8000).

For detailed API registration, see [`API_SETUP_GUIDE.md`](API_SETUP_GUIDE.md).  
For full deployment instructions (Cloud Run, AWS, Heroku), see [`DEPLOYMENT-GUIDE.md`](DEPLOYMENT-GUIDE.md).

---