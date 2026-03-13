# TravelBot - AI Travel Assistant

**Live Demo:** [http://travel-assistant-alb-318455494.us-east-1.elb.amazonaws.com/](http://travel-assistant-alb-318455494.us-east-1.elb.amazonaws.com/)

_If the demo link is unavailable, you can run the project locally by following the setup instructions below._

_See also: [API_SETUP_GUIDE.md](API_SETUP_GUIDE.md) and [DEPLOYMENT-GUIDE.md](DEPLOYMENT-GUIDE.md) for detailed deployment instructions._

A sophisticated AI-powered travel chatbot built with **LangChain**, **OpenAI SDK**, and **FastAPI**, featuring real-time WebSocket chat, function calling, text-to-speech, persistent multi-user conversations, vector-based memory with ChromaDB, and external API integrations for comprehensive travel planning assistance.

---

## 🌟 Features

### Core

- **🏨 Hotel Search:** Find and compare hotels with pricing, ratings, and amenities
- **✈️ Flight Search:** Search flights with multiple options for different dates
- **🌤️ Weather Info:** Get weather forecasts for travel planning
- **🎭 Local Activities:** Discover activities, attractions, and experiences
- **💬 Real-time Chat:** WebSocket-powered instant messaging
- **🔧 Function Calling:** OpenAI function calling for dynamic data retrieval
- **🗣️ Text-to-Speech:** Convert chatbot responses to speech for accessible, hands-free interaction

### Advanced

- **Multi-turn Conversations:** Context-aware conversation management
- **Conversation History:** Persistent chat history per session
- **Mock Data Generation:** Realistic travel data simulation
- **Responsive Web UI:** Modern, mobile-friendly interface
- **Connection Management:** Auto-reconnection and status indicators
- **Semantic Memory:** Uses OpenAI embeddings to vectorize conversation data for improved context retention and retrieval (via ChromaDB)

---

## 🚀 Technologies Used

- **Backend:** FastAPI + Python 3.10+
- **AI Framework:** LangChain with OpenAI SDK (GPT-4o-mini, function calling & embeddings)
- **Frontend:** Modern Vanilla JavaScript + WebSockets
- **Styling:** Custom CSS with responsive design
- **Database:** ChromaDB (Vector database for semantic search and conversation memory)
- **Real-time Communication:** WebSocket for instant messaging
- **Text-to-Speech:** OpenAI TTS API integration
- **External APIs:** RapidAPI (Hotels), Amadeus (Flights), OpenWeatherMap (Weather)
- **Containerization:** Docker + Docker Compose
- **Deployment:** AWS ECS with Application Load Balancer (ALB) and SSL support

---

## 📋 Setup Instructions

### Prerequisites

- Python 3.10+
- OpenAI API key (required)
- Additional API keys for enhanced features (optional - see [API_SETUP_GUIDE.md](API_SETUP_GUIDE.md))

### Installation

1. **Clone the project:**

   ```bash
   git clone <repository-url>
   cd TravelAssistantChatBot_Agent_v3
   ```

2. **Create virtual environment:**

   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables:**

   ```bash
   cp .env.example .env
   # Edit .env with your API keys (see API_SETUP_GUIDE.md)
   ```

5. **Run the application:**

   Choose one of the following options:

   ```bash
   # Option 1: Direct Python execution
   python main.py

   # Option 2: Using the startup script (macOS/Linux)
   ./start.sh

   # Option 3: Using VS Code task
   # Use "Run Travel Assistant" task in VS Code

   # Option 4: Using Docker
   docker-compose up --build
   ```

6. **Open in browser:** [http://localhost:8000](http://localhost:8000)

---

## 📁 Project Structure

```text
TravelAssistantChatBot_Agent_v3/
├── main.py                    # Main FastAPI application with LangChain integration
├── requirements.txt           # Python dependencies
├── .env.example              # Example environment configuration
├── start.sh                  # Startup script for macOS/Linux
├── Dockerfile               # Docker container configuration
├── docker-compose.yml       # Docker Compose for easy deployment
├── Makefile                 # Build and development commands
├── README.md                # This file
├── API_SETUP_GUIDE.md       # API setup documentation
├── DEPLOYMENT-GUIDE.md      # Complete deployment guide
├── chroma_data/             # ChromaDB persistent vector database
├── templates/               # Jinja2 HTML templates
│   ├── index.html          # Main chat interface
│   └── result.html         # Results/summary template
├── static/                  # Static web assets
│   ├── favicon.ico         # Application favicon
│   └── favicon.svg         # SVG favicon
├── __pycache__/            # Python cache files
├── .vscode/                # VS Code configuration
├── deploy-*.sh             # AWS deployment scripts
├── setup-*.sh              # Infrastructure setup scripts
└── cleanup-*.sh            # Resource cleanup scripts
```

---

## 💡 Usage Examples

Try these prompts in the chat:

- "Plan a 3-day trip to Rome"
- "Find me a hotel in Paris for next weekend"
- "Search flights from New York to Tokyo"
- "What's the weather like in London?"
- "Suggest cultural activities in Barcelona"

---

## 🔧 API Endpoints

### WebSocket

- `ws://localhost:8000/ws/{user_id}/{conversation_id}` — Real-time chat with multi-user support

### REST API

- `POST /api/chat` — Send chat message with multi-user support
- `GET /api/conversation/{user_id}/{conversation_id}` — Get conversation history
- `DELETE /api/conversation/{user_id}/{conversation_id}` — Clear conversation
- `GET /api/users/{user_id}/conversations` — Get all conversations for a user
- `POST /api/tts` — Generate text-to-speech audio
- `GET /api/knowledge/search` — Search travel knowledge base
- `GET /api/stats` — Get system statistics
- `GET /health` — Health check endpoint

### LangChain Tools (Function Calling)

The chatbot uses LangChain's tool system with OpenAI's function calling for dynamic data retrieval:

- `get_current_date_time()` — Get current date and time information
- `search_hotels(destination, check_in, check_out, guests)` — Hotel search with real pricing
- `search_flights(origin, destination, departure_date, return_date)` — Flight search with multiple options
- `get_weather(city, date)` — Weather forecasts and conditions
- `get_local_activities(destination, activity_type)` — Activities, attractions, and experiences
- `exchange_currency(amount, from_currency, to_currency)` — Real-time currency conversion

---

## 🏗️ Architecture

### Backend Architecture

```text
main.py (1865 lines)
├── FastAPI Application        # Core web framework
├── LangChain Integration      # AI agent orchestration
│   ├── OpenAI Chat Model     # GPT-4o-mini for conversations
│   ├── Tool Decorators       # Function calling tools
│   ├── Agent Executor        # Conversation management
│   └── Prompt Templates      # Structured prompts
├── ChromaDB Vector Store      # Persistent memory and knowledge
│   ├── Conversation History  # User conversation embeddings
│   ├── Travel Knowledge      # Domain-specific knowledge base
│   └── Semantic Search       # Context-aware retrieval
├── WebSocket Manager          # Real-time communication
├── Text-to-Speech API         # OpenAI TTS integration
├── Mock Data Generators       # Realistic travel data simulation
└── External API Integrations  # Real travel service APIs
```

### Frontend Architecture

```text
templates/index.html (2041 lines)
├── TravelChatbot Class        # Main chat interface logic
├── WebSocket Client           # Real-time communication
├── Message Rendering          # Markdown with syntax highlighting
├── Audio Playback             # TTS integration with controls
├── User Session Management    # Multi-user conversation handling
├── Connection Management      # Auto-reconnection and status
└── Responsive UI Components   # Modern, mobile-friendly design
```

### Data Persistence

```text
ChromaDB Vector Database
├── chroma_data/              # Primary persistent storage
│   ├── user_conversations_v2 # Multi-user conversation history
│   └── travel_knowledge      # Travel expertise and recommendations
├── OpenAI Embeddings         # text-embedding-3-small
├── Semantic Search           # Context-aware information retrieval
└── Conversation Memory       # Persistent context across sessions
```

---

## 🌐 Project Context

This project demonstrates advanced AI chatbot development using modern technologies:

### Technical Achievements

- **LangChain Agent Integration:** Sophisticated conversation management with tool-based architecture
- **Multi-User Persistence:** ChromaDB-powered conversation memory across sessions
- **Real-Time Communication:** WebSocket implementation for instant messaging
- **API Integration Strategy:** Graceful fallbacks from real APIs to intelligent mock data
- **Containerized Deployment:** Docker-ready with multiple deployment options
- **Voice Capabilities:** OpenAI TTS integration with customizable voices and speed

### Problem Solved

The travel planning complexity challenge is addressed through:

- **Unified Interface:** Single chatbot for hotels, flights, weather, and activities
- **Context Awareness:** Remembers preferences and previous conversations
- **Real-Time Data:** Live weather, pricing, and availability information
- **Intelligent Recommendations:** AI-powered suggestions based on user preferences
- **Comprehensive Planning:** End-to-end travel assistance from planning to booking guidance

---

## 🚀 Getting Started

### Quick Start (Local Development)

```bash
# 1. Navigate to project directory
cd TravelAssistantChatBot_Agent_v3

# 2. Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Setup environment variables
cp .env.example .env
# Edit .env with your OpenAI API key

# 5. Run the application
python main.py
```

### Docker Deployment

```bash
# Quick Docker setup
docker-compose up --build
```

### VS Code Tasks

The project includes pre-configured VS Code tasks:

```bash
# Available tasks:
# - "Run Travel Assistant"     # Start the main application
# - "Run with Uvicorn"         # Start with Uvicorn server
# - "Debug Workflow"           # Debug mode
# - "Install Dependencies"     # Install Python packages
# - "Clean Cache"             # Clean Python cache
# - "Reset Database"          # Reset ChromaDB
```

### Try these prompts

- "Plan a 3-day trip to Rome"
- "Find me a hotel in Paris for next weekend"
- "Search flights from New York to Tokyo"
- "What's the weather like in London today?"
- "Suggest cultural activities in Barcelona"

---

## 📝 Development Notes

### Core Features

- **LangChain Integration:** Uses LangChain agents for sophisticated conversation management
- **Multi-User Support:** Each user maintains separate conversation history and context
- **Persistent Memory:** ChromaDB stores vectorized conversations for semantic search
- **Real-Time Communication:** WebSocket implementation for instant responses
- **API Integration:** Supports both real APIs and intelligent mock data fallbacks
- **Enhanced TTS:** OpenAI TTS with voice selection and speed control
- **Containerized Deployment:** Docker and Docker Compose support
- **Multiple Deployment Options:** Docker, cloud providers, and local deployment support

### Technical Highlights

- **Vector Storage:** Conversations and knowledge stored as embeddings in ChromaDB
- **Semantic Search:** Retrieves relevant context from conversation history
- **Tool-Based Architecture:** LangChain tools for modular function calling
- **Error Handling:** Graceful fallbacks for API failures
- **Date Awareness:** Dynamic date/time handling for accurate responses
- **Knowledge Base:** Built-in travel expertise accessible via semantic search

### File Structure

- `main.py` - Complete FastAPI application with LangChain integration (1400+ lines)
- `chroma_data/` and `chroma_db/` - Persistent vector database storage
- `templates/` - HTML templates for web interface
- `static/` - Static assets (currently empty, can be used for custom CSS/JS)
- Multiple deployment configurations (Dockerfile, docker-compose.yml, Procfiles)

### Important Notes

- **Environment Setup:** Copy `.env.example` to `.env` and add your OpenAI API key (minimum requirement)
- **Startup Script:** Use `start.sh` for Linux/Mac or `python main.py` for Windows
- **Docker Support:** Full containerization with `docker-compose.yml` for easy deployment
- **Deployment Ready:** Docker containerization and configuration for cloud platforms
- **Data Persistence:** ChromaDB automatically creates and maintains vector storage
- **Multi-Platform:** Works on Windows, Linux, and macOS with appropriate startup commands

---

## 🛠️ Development Setup

### For Local Development

```bash
# Install development dependencies
pip install black flake8 pytest

# Format code
black main.py

# Run linting
flake8 main.py

# Run tests
python -m pytest  # (if tests are added)
```

### Environment Variables

```bash
# Required (minimum for basic functionality)
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL_NAME=gpt-4o-mini

# Optional API Keys (for enhanced features)
RAPIDAPI_KEY=your_rapidapi_key_here
AMADEUS_API_KEY=your_amadeus_api_key_here
AMADEUS_API_SECRET=your_amadeus_api_secret_here
OPENWEATHER_API_KEY=your_openweather_api_key_here
FOURSQUARE_API_KEY=your_foursquare_api_key_here
EXCHANGERATE_API_KEY=your_exchangerate_api_key_here

# Database Configuration
CHROMA_DB_PATH=./chroma_data
```

### Deployment Options

```bash
# Local development
python main.py

# Using startup script (macOS/Linux)
./start.sh

# Using Docker
docker-compose up --build

# Using Uvicorn directly
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Available Make Commands

```bash
make help          # Show available commands
make install       # Install dependencies
make run          # Run the application
make clean        # Clean cache and generated files
make lint         # Run code linting
make format       # Format code with black
make check        # Run all code quality checks
make test         # Run unit tests
make env-check    # Check environment variables
```

---

## 🔮 Future Enhancements

- **Enhanced API Integration:** Full integration with real travel APIs (Booking.com, Expedia, etc.)
- **Advanced User Profiles:** Detailed user preferences and travel history
- **Booking Integration:** Direct booking capabilities with payment processing
- **Multi-language Support:** International language support with localization
- **Voice Interface:** Speech-to-text input for hands-free interaction
- **Trip Budget Tracking:** Comprehensive budget management and recommendations
- **Mobile App:** React Native or Flutter mobile application
- **Social Features:** Trip sharing and collaborative planning
- **Advanced Analytics:** User behavior and preference analytics
- **Plugin System:** Custom integrations for third-party travel services
- **Offline Mode:** Cached responses for limited connectivity scenarios
- **AI Trip Planner:** Automated itinerary generation based on preferences

---

## 📋 Additional Resources

- **[API_SETUP_GUIDE.md](API_SETUP_GUIDE.md)** - Detailed API key setup instructions
- **[DEPLOYMENT-GUIDE.md](DEPLOYMENT-GUIDE.md)** - Complete deployment guide for AWS and other platforms
- **[FastAPI Documentation](https://fastapi.tiangolo.com/)** - Web framework documentation
- **[LangChain Documentation](https://python.langchain.com/)** - AI framework documentation
- **[ChromaDB Documentation](https://docs.trychroma.com/)** - Vector database documentation
- **[OpenAI API Documentation](https://platform.openai.com/docs)** - AI API documentation

---

## 📊 Project Statistics

- **Main Application:** 1,865 lines of Python code
- **Frontend Interface:** 2,041 lines of HTML/CSS/JavaScript
- **Total Features:** 20+ integrated APIs and tools
- **Database Collections:** 2 ChromaDB collections with vector embeddings
- **Deployment Scripts:** 10+ AWS deployment and management scripts
- **Documentation:** 3 comprehensive guides (README, API Setup, Deployment)

---

## 🏆 Key Features Summary

### Core Capabilities

- ✅ **Real-time Chat** - WebSocket-powered instant messaging
- ✅ **AI-Powered Responses** - LangChain + OpenAI GPT-4o-mini
- ✅ **Function Calling** - Dynamic tool execution for travel data
- ✅ **Vector Memory** - ChromaDB for persistent conversation context
- ✅ **Text-to-Speech** - OpenAI TTS with voice and speed control
- ✅ **Multi-user Support** - Concurrent user sessions and conversation history

### Travel Services

- 🏨 **Hotel Search** - Real-time pricing and availability
- ✈️ **Flight Search** - Multiple airline and route options
- 🌤️ **Weather Forecasts** - Current conditions and forecasts
- 🎭 **Local Activities** - Attractions and experiences
- 💱 **Currency Exchange** - Real-time conversion rates
- 📍 **Location Services** - Destination information and recommendations

### Technical Excellence

- 🐳 **Docker Ready** - Full containerization with Docker Compose
- ☁️ **AWS Deployment** - ECS with ALB and SSL termination
- 🔄 **Auto-scaling** - Configurable for high availability
- 🛡️ **Security** - API key management and secure connections
- 📱 **Responsive Design** - Mobile-friendly interface
- 🔍 **Semantic Search** - Context-aware information retrieval

---

**Built with ❤️ using LangChain, OpenAI, FastAPI, and ChromaDB**
