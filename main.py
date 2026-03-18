"""
Travel Assistant Chatbot using LangChain and OpenAI

Advanced travel chatbot with LangChain agents, tool decorators, persistent multi-user chat history,
and real-time conversation management for comprehensive travel assistance.
"""

import asyncio
import base64
import json
import os
import random
import re
import uuid
import warnings
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import chromadb
import httpx
import uvicorn
from amadeus import Client, ResponseError
from chromadb.utils import embedding_functions
from dotenv import load_dotenv
from fastapi import (FastAPI, HTTPException, Request, WebSocket,
                     WebSocketDisconnect)
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
# LangChain / LangGraph imports
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from openai import OpenAI
from pydantic import BaseModel, Field

# Memory optimization imports
import psutil
import gc

from travel_knowledge_data import travel_knowledge

warnings.filterwarnings("ignore")

# Load environment variables
load_dotenv()

# FastAPI app initialization
app = FastAPI(
    title="Travel Assistant Chatbot with LangChain",
    description="AI-powered travel assistant with LangChain agents, real-time chat, hotel booking, flight search, and weather information",
    version="3.0.0"
)

# Setup templates and static files
templates = Jinja2Templates(directory="templates")

# Create templates and static directories if they don't exist
os.makedirs("templates", exist_ok=True)
os.makedirs("static", exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# ===== LAZY INITIALIZATION SYSTEM =====
# Global state for lazy-loaded resources
_INIT_STATE = {
    "clients_initialized": False,
    "knowledge_base_initialized": False,
    "tts_initialized": False,
    "initialization_lock": asyncio.Lock()  # Prevent simultaneous init
}

# Lazy-loaded global clients (initialized to None, set during ensure_clients_initialized)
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
        # Double-check after acquiring lock
        if _INIT_STATE["clients_initialized"]:
            return
            
        try:
            print("🚀 Initializing AI clients on first request...")
            
            # LangChain OpenAI Client Setup
            llm = ChatOpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                model=os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini"),
                temperature=0.7,
                max_tokens=1500  # type: ignore
            )
            
            # OpenAI Client for TTS (uses standard OpenAI API)
            openai_tts_client = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY")
            )
            
            # ChromaDB Setup for Vector Storage with memory optimization
            chroma_db_path = os.getenv("CHROMA_DB_PATH", "./chroma_db")
            chroma_client = chromadb.PersistentClient(path=chroma_db_path)
            
            # Initialize OpenAI embedding function for ChromaDB with memory optimization
            openai_ef = embedding_functions.OpenAIEmbeddingFunction(
                api_key=os.getenv("OPENAI_API_KEY"),
                model_name="text-embedding-3-small"
            )  # type: ignore
            
            # Memory optimization: Limit ChromaDB cache size
            os.environ["CHROMA_CACHE_SIZE"] = os.getenv("CHROMA_CACHE_SIZE", "50")  # Limit to 50 items
            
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
            # First ensure clients are initialized
            await ensure_clients_initialized()
            
            # Test if OpenAI TTS client is properly configured
            if not os.getenv("OPENAI_API_KEY"):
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

def text_to_speech(text: str, max_length: int = 200, speed: float = 1.0, voice: str = "alloy", model: str = "tts-1") -> Optional[str]:
    """Convert text to speech using OpenAI TTS API and return base64 encoded audio"""
    try:        
        # Check if TTS is available (client initialized and API key present)
        if not TTS_AVAILABLE or openai_tts_client is None:
            print("❌ TTS not available")
            return None
        
        # Truncate text if too long
        if len(text) > max_length:
            text = text[:max_length] + "..."
        
        # Clamp speed to OpenAI TTS supported range (0.25 to 4.0)
        speed = max(0.25, min(4.0, speed))
        
        # Validate voice options
        valid_voices = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]
        if voice not in valid_voices:
            voice = "alloy"  # fallback to default
        
        # Validate model options
        valid_models = ["tts-1", "tts-1-hd"]
        if model not in valid_models:
            model = "tts-1"  # fallback to default
        
        # Call OpenAI TTS API
        response = openai_tts_client.audio.speech.create(
            model=model,
            voice=voice,
            input=text,
            speed=speed,
            response_format="mp3"  # MP3 is more efficient than wav
        )
        
        # Get audio data as bytes
        audio_data = response.content
        
        # Encode as base64
        audio_base64 = base64.b64encode(audio_data).decode('utf-8')
        
        return audio_base64
    
    except Exception as e:
        print(f"❌ TTS Error: {e}")
        return None

# ===== LANGCHAIN TOOLS WITH DECORATORS =====

@tool
def get_current_date_time() -> str:
    """Get the current date and time. Use this tool when users ask about 'today', 'now', 'current time', or any date-related queries."""
    current_time = datetime.now(timezone.utc)
    return f"Current UTC date and time: {current_time.strftime('%Y-%m-%d %H:%M:%S %Z')}. Today is {current_time.strftime('%A, %B %d, %Y')}."

@tool
async def search_hotels(destination: str, check_in: str, check_out: str, guests: int = 2) -> str:
    """Search for hotels in a specific destination with check-in and check-out dates.
    
    Args:
        destination: The destination city or location
        check_in: Check-in date in YYYY-MM-DD format
        check_out: Check-out date in YYYY-MM-DD format
        guests: Number of guests (default: 2)
    """
    try:
        rapidapi_key = os.getenv("RAPIDAPI_KEY")
        if not rapidapi_key:
            return await _mock_hotel_search(destination, check_in, check_out, guests)
        
        RAPIDAPI_HOST = "apidojo-booking-v1.p.rapidapi.com"
        rapidapi_headers = {
            "x-rapidapi-key": rapidapi_key,
            "x-rapidapi-host": RAPIDAPI_HOST,
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient() as client:
            # Step 1: Autocomplete to get bounding box coordinates for the destination
            autocomplete_url = f"https://{RAPIDAPI_HOST}/locations/auto-complete"
            autocomplete_params = {"text": destination, "languagecode": "en-us"}

            ac_response = await client.get(autocomplete_url, params=autocomplete_params, headers=rapidapi_headers, timeout=10)

            if ac_response.status_code != 200:
                return await _mock_hotel_search(destination, check_in, check_out, guests)

            ac_data = ac_response.json()
            if not ac_data:
                return await _mock_hotel_search(destination, check_in, check_out, guests)

            # Extract bounding box from the first result
            first = ac_data[0] if isinstance(ac_data, list) else None
            if not first:
                return await _mock_hotel_search(destination, check_in, check_out, guests)

            # Build a bounding box: prefer result bbox, else use center ± 0.3 degrees
            b = first.get("b_box") or first.get("bbox")
            if b and len(b) >= 4:
                # b_box format may vary; ensure [lat_min, lat_max, lon_min, lon_max]
                bbox = f"{b[0]},{b[1]},{b[2]},{b[3]}"
            else:
                lat = float(first.get("latitude", first.get("lat", 0)) or 0)
                lon = float(first.get("longitude", first.get("lng", 0)) or 0)
                if lat == 0 and lon == 0:
                    return await _mock_hotel_search(destination, check_in, check_out, guests)
                delta = 0.3
                bbox = f"{lat - delta},{lat + delta},{lon - delta},{lon + delta}"

            # Step 2: List hotels by map (bounding box)
            hotels_url = f"https://{RAPIDAPI_HOST}/properties/list-by-map"
            hotels_params = {
                "arrival_date": check_in,
                "departure_date": check_out,
                "room_qty": "1",
                "guest_qty": str(guests),
                "bbox": bbox,
                "search_id": "none",
                "price_filter_currencycode": "USD",
                "languagecode": "en-us",
                "travel_purpose": "leisure",
                "order_by": "popularity",
                "offset": "0"
            }

            hotels_response = await client.get(hotels_url, params=hotels_params, headers=rapidapi_headers, timeout=15)
            
            if hotels_response.status_code != 200:
                return await _mock_hotel_search(destination, check_in, check_out, guests)
            
            hotels_data = hotels_response.json()
            
            # Parse hotel results — apidojo-booking-v1 list-by-map response
            hotels = []
            raw_results = hotels_data.get("result", [])
            if isinstance(raw_results, dict):
                raw_results = raw_results.get("hotel_list", [])
            for hotel in raw_results[:5]:
                # Prefer priceBreakdown, fall back to min_total_price
                price = 0
                pb = hotel.get("priceBreakdown") or {}
                if pb:
                    gp = pb.get("grossPrice") or pb.get("all_inclusive_amount") or {}
                    price = gp.get("value", gp.get("amount", 0))
                if not price:
                    price = hotel.get("min_total_price", hotel.get("price", 0))

                hotel_info = {
                    "name": hotel.get("name", hotel.get("hotel_name", "Unknown Hotel")),
                    "price": price,
                    "rating": hotel.get("reviewScore", hotel.get("review_score", 0)),
                    "amenities": hotel.get("hotel_facilities", [])[:4],
                    "location": hotel.get("address", destination),
                    "image_url": (hotel.get("photoUrls") or [hotel.get("main_photo_url", "")])[0],
                    "description": hotel.get("hotel_name_trans", hotel.get("name", ""))
                }
                hotels.append(hotel_info)
            
            result = {
                "destination": destination,
                "check_in": check_in,
                "check_out": check_out,
                "guests": guests,
                "hotels": hotels,
                "booking_links": {
                    "booking_com": f"https://www.booking.com/searchresults.html?ss={destination.replace(' ', '+')}&checkin={check_in}&checkout={check_out}&group_adults={guests}&no_rooms=1",
                    "expedia": f"https://www.expedia.com/Hotel-Search?destination={destination.replace(' ', '+')}&startDate={check_in}&endDate={check_out}&rooms=1&adults={guests}",
                    "hotels_com": f"https://www.hotels.com/search.do?destination={destination.replace(' ', '+')}&startDate={check_in}&endDate={check_out}&rooms=1&adults={guests}",
                    "agoda": f"https://www.agoda.com/search?city={destination.replace(' ', '+')}&checkIn={check_in}&checkOut={check_out}&rooms=1&adults={guests}",
                    "kayak": f"https://www.kayak.com/hotels/{destination.replace(' ', '-')}-c0/{check_in}/{check_out}/{guests}guests"
                },
                "booking_note": "Click on any of the booking links above to compare prices and book your preferred hotel directly with the booking platform."
            }
            
            return json.dumps(result)
            
    except Exception as e:
        print(f"Hotel search error: {e}")
        return await _mock_hotel_search(destination, check_in, check_out, guests)

@tool
async def search_flights(origin: str, destination: str, departure_date: str, return_date: Optional[str] = None) -> str:
    """Search for flights between two cities with departure and optional return dates using Amadeus Python library.
    
    Args:
        origin: Origin city or airport (required - where you're flying FROM)
        destination: Destination city or airport (required - where you're flying TO)
        departure_date: Departure date in YYYY-MM-DD format
        return_date: Return date in YYYY-MM-DD format (optional for round trip)
    """
    # Validate required parameters
    if not origin or not origin.strip():
        raise ValueError("Origin city/airport is required for flight search. Please specify where you want to fly FROM (origin city or airport). Example: 'Search flights from New York to Paris on 2025-07-25'")
    
    if not destination or not destination.strip():
        raise ValueError("Destination city/airport is required for flight search. Please specify where you want to fly TO (destination city or airport). Example: 'Search flights from New York to Paris on 2025-07-25'")
    
    if not departure_date or not departure_date.strip():
        raise ValueError("Departure date is required for flight search. Please specify when you want to depart. Use format YYYY-MM-DD, like '2025-07-25'")
    
    # Validate departure date format
    try:
        departure_date_obj = datetime.strptime(departure_date, "%Y-%m-%d").date()
        current_date = datetime.now(timezone.utc).date()
        
        # Auto-correct year if the date is in the past (LLM may infer a stale year)
        if departure_date_obj < current_date:
            corrected = departure_date_obj.replace(year=current_date.year)
            if corrected < current_date:
                corrected = departure_date_obj.replace(year=current_date.year + 1)
            departure_date = corrected.strftime("%Y-%m-%d")
            departure_date_obj = corrected
            
    except ValueError as e:
        raise ValueError(f"Invalid departure date format: {departure_date}. Please use YYYY-MM-DD format for the departure date. Example: '2025-07-25' for July 25, 2025")
    
    # Validate return date if provided
    if return_date:
        try:
            return_date_obj = datetime.strptime(return_date, "%Y-%m-%d").date()
            
            # Auto-correct year for return date as well
            if return_date_obj < current_date:
                corrected_ret = return_date_obj.replace(year=current_date.year)
                if corrected_ret < current_date:
                    corrected_ret = return_date_obj.replace(year=current_date.year + 1)
                return_date = corrected_ret.strftime("%Y-%m-%d")
                return_date_obj = corrected_ret
            
            # Check if return date is before departure date
            if return_date_obj <= departure_date_obj:
                raise ValueError(f"Return date {return_date} must be after departure date {departure_date}. Return date should be later than departure date")
                
        except ValueError as e:
            raise ValueError(f"Invalid return date format: {return_date}. Please use YYYY-MM-DD format for the return date. Example: '2025-08-01' for August 1, 2025")
    
    amadeus_key = os.getenv("AMADEUS_API_KEY")
    amadeus_secret = os.getenv("AMADEUS_API_SECRET")
    
    if not amadeus_key or not amadeus_secret:
        raise ValueError("Amadeus API credentials not configured. Please set AMADEUS_API_KEY and AMADEUS_API_SECRET environment variables.")
    
    # Initialize Amadeus client
    amadeus = Client(
        client_id=amadeus_key,
        client_secret=amadeus_secret
    )
    
    # Helper function to get airport code from city name
    def get_airport_code(city_name: str) -> str:
        """Convert city name to airport code with common city mappings"""
        # Common city to airport code mappings
        city_mappings = {
            # Vietnam
            "ho chi minh city": "SGN",
            "hcmc": "SGN", 
            "saigon": "SGN",
            "hanoi": "HAN",
            "da nang": "DAD",
            "hue": "HUI",
            "nha trang": "CXR",
            "dalat": "DLI",
            "can tho": "VCA",
            "vung tau": "VCS",
            
            # Major international cities
            "new york": "JFK",
            "ny": "JFK",
            "los angeles": "LAX",
            "la": "LAX",
            "london": "LHR",
            "paris": "CDG",
            "tokyo": "HND",
            "shanghai": "PVG",
            "beijing": "PEK",
            "bangkok": "BKK",
            "singapore": "SIN",
            "seoul": "ICN",
            "dubai": "DXB",
            "sydney": "SYD",
            "melbourne": "MEL",
            "toronto": "YYZ",
            "vancouver": "YVR",
            "mumbai": "BOM",
            "delhi": "DEL",
            "moscow": "SVO",
            "berlin": "BER",
            "madrid": "MAD",
            "rome": "FCO",
            "amsterdam": "AMS",
            "zurich": "ZRH",
            "frankfurt": "FRA",
            "chicago": "ORD",
            "san francisco": "SFO",
            "boston": "BOS",
            "washington dc": "IAD",
            "dallas": "DFW",
            "miami": "MIA",
            "atlanta": "ATL",
            "las vegas": "LAS",
            "orlando": "MCO",
            "houston": "IAH",
            "philadelphia": "PHL",
            "phoenix": "PHX",
            "seattle": "SEA",
            "denver": "DEN",
            "minneapolis": "MSP",
            "portland": "PDX",
            "salt lake city": "SLC",
            "honolulu": "HNL",
            "anchorage": "ANC",
            "guam": "GUM",
            "saipan": "SPN"
        }
        
        # Clean and normalize city name
        normalized_city = city_name.lower().strip()
        
        # Check if it's already an airport code (3 letters)
        if len(normalized_city) == 3 and normalized_city.isalpha():
            return normalized_city.upper()
        
        # Check city mappings
        if normalized_city in city_mappings:
            return city_mappings[normalized_city]
        
        # Try partial matches for common patterns
        for key, code in city_mappings.items():
            if key in normalized_city or normalized_city in key:
                return code
        
        # Fall back to first 3 letters if no mapping found
        return city_name[:3].upper().strip()
    
    # Get airport codes
    origin_code = get_airport_code(origin)
    destination_code = get_airport_code(destination)
    
    # Validate airport codes
    if len(origin_code) != 3 or not origin_code.isalpha():
        raise ValueError(f"Invalid origin airport code: '{origin_code}'. Please provide a valid city name or airport code. For example: 'Ho Chi Minh City' or 'SGN'")
    
    if len(destination_code) != 3 or not destination_code.isalpha():
        raise ValueError(f"Invalid destination airport code: '{destination_code}'. Please provide a valid city name or airport code. For example: 'Hanoi' or 'HAN'")
    
    # Search for flight offers
    search_params = {
        "originLocationCode": origin_code,
        "destinationLocationCode": destination_code,
        "departureDate": departure_date,
        "adults": 1,
        "max": 5
    }
    
    if return_date:
        search_params["returnDate"] = return_date
    
    try:
        # Use Amadeus Python library to search flights
        flight_offers = amadeus.shopping.flight_offers_search.get(**search_params)
    
    except Exception as e:
        raise ValueError(f"Flight search failed: {str(e)}. This could be due to invalid airport codes, dates, or API issues. Please check your input and try again.")
    
    # Parse flight results
    outbound_flights = []
    return_flights = []
    
    for offer in flight_offers.data[:3]:
        itineraries = offer.get("itineraries", [])
        
        if len(itineraries) > 0:
            outbound = itineraries[0]
            segments = outbound.get("segments", [])
            
            if segments:
                first_segment = segments[0]
                last_segment = segments[-1]
                
                flight_info = {
                    "airline": first_segment.get("carrierCode", "Unknown"),
                    "flight_number": f"{first_segment.get('carrierCode', 'XX')}{first_segment.get('number', '000')}",
                    "departure_time": first_segment.get("departure", {}).get("at", "")[-8:-3],
                    "arrival_time": last_segment.get("arrival", {}).get("at", "")[-8:-3],
                    "price": float(offer.get("price", {}).get("total", "0")),
                    "duration": outbound.get("duration", ""),
                    "stops": len(segments) - 1
                }
                outbound_flights.append(flight_info)
        
        if len(itineraries) > 1:
            return_flight = itineraries[1]
            segments = return_flight.get("segments", [])
            
            if segments:
                first_segment = segments[0]
                last_segment = segments[-1]
                
                flight_info = {
                    "airline": first_segment.get("carrierCode", "Unknown"),
                    "flight_number": f"{first_segment.get('carrierCode', 'XX')}{first_segment.get('number', '000')}",
                    "departure_time": first_segment.get("departure", {}).get("at", "")[-8:-3],
                    "arrival_time": last_segment.get("arrival", {}).get("at", "")[-8:-3],
                    "price": float(offer.get("price", {}).get("total", "0")),
                    "duration": return_flight.get("duration", ""),
                    "stops": len(segments) - 1
                }
                return_flights.append(flight_info)
    
    result = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "outbound_flights": outbound_flights,
        "booking_links": {
            "expedia": f"https://www.expedia.com/Flights-Search?trip=oneway&leg1=from:{origin.replace(' ', '+')},to:{destination.replace(' ', '+')},departure:{departure_date}",
            "kayak": f"https://www.kayak.com/flights/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}",
            "google_flights": f"https://www.google.com/travel/flights?q=Flights%20from%20{origin.replace(' ', '%20')}%20to%20{destination.replace(' ', '%20')}%20on%20{departure_date}",
            "skyscanner": f"https://www.skyscanner.com/transport/flights/{origin.replace(' ', '-').lower()}/{destination.replace(' ', '-').lower()}/{departure_date.replace('-', '')}",
            "momondo": f"https://www.momondo.com/flight-search/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}"
        },
        "booking_note": "Click on any of the booking links above to compare prices and book your preferred flight directly with the airline or travel agency."
    }
    
    if return_date and return_flights:
        result["return_date"] = return_date
        result["return_flights"] = return_flights
        # Update booking links for round trip
        result["booking_links"] = {
            "expedia": f"https://www.expedia.com/Flights-Search?trip=roundtrip&leg1=from:{origin.replace(' ', '+')},to:{destination.replace(' ', '+')},departure:{departure_date}&leg2=from:{destination.replace(' ', '+')},to:{origin.replace(' ', '+')},departure:{return_date}",
            "kayak": f"https://www.kayak.com/flights/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}/{return_date}",
            "google_flights": f"https://www.google.com/travel/flights?q=Flights%20from%20{origin.replace(' ', '%20')}%20to%20{destination.replace(' ', '%20')}%20on%20{departure_date}%20returning%20{return_date}",
            "skyscanner": f"https://www.skyscanner.com/transport/flights/{origin.replace(' ', '-').lower()}/{destination.replace(' ', '-').lower()}/{departure_date.replace('-', '')}/{return_date.replace('-', '')}",
            "momondo": f"https://www.momondo.com/flight-search/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}/{return_date}"
        }
    
    return json.dumps(result)

@tool
async def get_weather(city: str, date: Optional[str] = None) -> str:
    """Get weather information for a specific city and date.
    
    Args:
        city: City name
        date: Date in YYYY-MM-DD format (optional, defaults to today)
    """
    try:
        openweather_key = os.getenv("OPENWEATHER_API_KEY")
        if not openweather_key:
            return await _mock_weather_data(city, date)
        
        # Parse and validate the date
        current_date = datetime.now(timezone.utc).date()
        if date:
            try:
                target_date = datetime.strptime(date, "%Y-%m-%d").date()
            except ValueError:
                return json.dumps({
                    "error": f"Invalid date format: {date}. Please use YYYY-MM-DD format.",
                    "city": city,
                    "date": date
                })
        else:
            target_date = current_date
            date = current_date.strftime("%Y-%m-%d")
        
        # Calculate days difference
        days_diff = (target_date - current_date).days
        
        # Check if date is too far in the future (OpenWeatherMap free plan supports up to 5 days forecast)
        if days_diff > 5:
            return json.dumps({
                "error": f"Weather data is not available for {date}. Weather forecasts are only available up to 5 days in the future.",
                "city": city,
                "date": date,
                "max_forecast_date": (current_date + timedelta(days=5)).strftime("%Y-%m-%d"),
                "suggestion": "Please choose a date within the next 5 days for accurate weather forecasts."
            })
        
        # Check if date is in the past (more than 1 day ago)
        if days_diff < -1:
            return json.dumps({
                "error": f"Historical weather data is not available for {date}. Please choose today's date or a future date within 5 days.",
                "city": city,
                "date": date,
                "suggestion": "For current weather, don't specify a date or use today's date."
            })
        
        async with httpx.AsyncClient() as client:
            # If requesting current/today's weather
            if days_diff <= 0:
                # Current weather endpoint
                weather_url = "https://api.openweathermap.org/data/2.5/weather"
                weather_params = {
                    "q": city,
                    "appid": openweather_key,
                    "units": "metric"
                }
                
                weather_response = await client.get(weather_url, params=weather_params)
                
                if weather_response.status_code != 200:
                    return await _mock_weather_data(city, date)
                
                weather_data = weather_response.json()
                
                result = {
                    "city": city,
                    "date": date,
                    "temperature": {
                        "current": round(weather_data["main"]["temp"]),
                        "feels_like": round(weather_data["main"]["feels_like"]),
                        "high": round(weather_data["main"]["temp_max"]),
                        "low": round(weather_data["main"]["temp_min"])
                    },
                    "condition": weather_data["weather"][0]["description"].title(),
                    "humidity": weather_data["main"]["humidity"],
                    "wind_speed": round(weather_data.get("wind", {}).get("speed", 0), 1),
                    "visibility": round(weather_data.get("visibility", 0) / 1000, 1),
                    "pressure": weather_data["main"]["pressure"],
                    "icon": weather_data["weather"][0]["icon"],
                    "data_type": "current"
                }
                
            else:
                # Future weather - use 5-day forecast
                forecast_url = "https://api.openweathermap.org/data/2.5/forecast"
                forecast_params = {
                    "q": city,
                    "appid": openweather_key,
                    "units": "metric"
                }
                
                forecast_response = await client.get(forecast_url, params=forecast_params)
                
                if forecast_response.status_code != 200:
                    return await _mock_weather_data(city, date)
                
                forecast_data = forecast_response.json()
                
                # Find forecast data for the target date
                target_date_str = target_date.strftime("%Y-%m-%d")
                matching_forecasts = []
                
                for item in forecast_data.get("list", []):
                    forecast_date = datetime.fromtimestamp(item["dt"], tz=timezone.utc).date()
                    if forecast_date == target_date:
                        matching_forecasts.append(item)
                
                if not matching_forecasts:
                    return json.dumps({
                        "error": f"No forecast data available for {date}",
                        "city": city,
                        "date": date,
                        "suggestion": "Try a date within the next 5 days."
                    })
                
                # Calculate temperature range and average conditions for the day
                temperatures = [item["main"]["temp"] for item in matching_forecasts]
                conditions = [item["weather"][0]["description"] for item in matching_forecasts]
                humidity_values = [item["main"]["humidity"] for item in matching_forecasts]
                wind_speeds = [item.get("wind", {}).get("speed", 0) for item in matching_forecasts]
                
                # Use the forecast closest to midday (12:00) for main condition
                midday_forecast = min(matching_forecasts, 
                                    key=lambda x: abs(datetime.fromtimestamp(x["dt"], tz=timezone.utc).hour - 12))
                
                result = {
                    "city": city,
                    "date": date,
                    "temperature": {
                        "high": round(max(temperatures)),
                        "low": round(min(temperatures)),
                        "average": round(sum(temperatures) / len(temperatures))
                    },
                    "condition": midday_forecast["weather"][0]["description"].title(),
                    "humidity": round(sum(humidity_values) / len(humidity_values)),
                    "wind_speed": round(sum(wind_speeds) / len(wind_speeds), 1),
                    "pressure": midday_forecast["main"]["pressure"],
                    "icon": midday_forecast["weather"][0]["icon"],
                    "data_type": "forecast",
                    "forecast_details": f"Based on {len(matching_forecasts)} forecast points throughout the day"
                }
            
            return json.dumps(result)
            
    except Exception as e:
        print(f"Weather API error: {e}")
        return await _mock_weather_data(city, date)

@tool
async def get_local_activities(destination: str, activity_type: str = "all") -> str:
    """Get local activities and attractions for a destination.
    
    Args:
        destination: Destination city or location
        activity_type: Type of activities to search for (cultural, adventure, food, all)
    """
    return await _mock_activities_data(destination, activity_type)

@tool
async def exchange_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert currency amounts from one currency to another using real-time exchange rates.
    
    Args:
        amount: Amount to convert
        from_currency: Source currency code (e.g., USD, EUR, VND)
        to_currency: Target currency code (e.g., USD, EUR, VND)
    """
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()
    
    exchangerate_api_key = os.getenv("EXCHANGERATE_API_KEY")
    
    if exchangerate_api_key:
        try:
            async with httpx.AsyncClient() as client:
                url = f"https://v6.exchangerate-api.com/v6/{exchangerate_api_key}/pair/{from_currency}/{to_currency}/{amount}"
                
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("result") == "success":
                        result = {
                            "source": "ExchangeRate-API.com",
                            "amount": amount,
                            "from_currency": from_currency,
                            "to_currency": to_currency,
                            "rate": data.get("conversion_rate"),
                            "exchanged_amount": round(data.get("conversion_result"), 2),
                            "last_update": data.get("time_last_update_utc")
                        }
                        return json.dumps(result)
                    else:
                        error_result = {
                            "error": f"Currency conversion failed: {data.get('error-type', 'Unknown error')}",
                            "source": "ExchangeRate-API.com"
                        }
                        return json.dumps(error_result)
        except Exception as e:
            error_result = {
                "error": f"API request failed: {str(e)}",
                "source": "ExchangeRate-API.com"
            }
            return json.dumps(error_result)
    
    error_result = {
        "error": "Currency conversion requires ExchangeRate-API key. Please add EXCHANGERATE_API_KEY to your .env file.",
        "setup_instructions": "1. Visit https://www.exchangerate-api.com/ 2. Sign up for free 3. Get API key 4. Add to .env",
        "supported_currencies": "160+ currencies including VND, USD, EUR, GBP, JPY, etc."
    }
    return json.dumps(error_result)

@tool
def parse_relative_date(relative_date: str, current_date_time: str) -> str:
    """Parse relative date expressions like 'tomorrow', 'next week' into YYYY-MM-DD format.
    
    IMPORTANT: Always call get_current_date_time first, then use the result here.
    
    Args:
        relative_date: Relative date expression (e.g., 'tomorrow', 'next week', 'this weekend')
        current_date_time: Current date/time string from get_current_date_time tool
    """
    try:
        # Extract the current date from the provided string
        # Format: "Current UTC date and time: 2025-07-18 06:37:57 UTC. Today is Friday, July 18, 2025."
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', current_date_time)
        if not date_match:
            return json.dumps({
                "error": "Could not parse current date from provided string",
                "provided_string": current_date_time,
                "suggestion": "Make sure to call get_current_date_time first"
            })
        
        current_date = datetime.strptime(date_match.group(1), "%Y-%m-%d").date()
        relative_lower = relative_date.lower().strip()
        
        # Parse relative dates
        if relative_lower in ['today']:
            target_date = current_date
        elif relative_lower in ['tomorrow']:
            target_date = current_date + timedelta(days=1)
        elif relative_lower in ['day after tomorrow']:
            target_date = current_date + timedelta(days=2)
        elif relative_lower in ['yesterday']:
            target_date = current_date - timedelta(days=1)
        elif 'next week' in relative_lower:
            # Next Monday
            days_ahead = 7 - current_date.weekday()
            if days_ahead <= 0:  # Today is Monday
                days_ahead += 7
            target_date = current_date + timedelta(days=days_ahead)
        elif 'this weekend' in relative_lower:
            # This Saturday
            days_ahead = 5 - current_date.weekday()  # Saturday = 5
            if days_ahead < 0:  # Past this week's Saturday
                days_ahead += 7
            target_date = current_date + timedelta(days=days_ahead)
        elif 'next weekend' in relative_lower:
            # Next Saturday
            days_ahead = 5 - current_date.weekday() + 7  # Next Saturday
            target_date = current_date + timedelta(days=days_ahead)
        elif 'next month' in relative_lower:
            # First day of next month
            if current_date.month == 12:
                target_date = current_date.replace(year=current_date.year + 1, month=1, day=1)
            else:
                target_date = current_date.replace(month=current_date.month + 1, day=1)
        elif re.match(r'in (\d+) days?', relative_lower):
            # "in 3 days", "in 1 day"
            days_match = re.match(r'in (\d+) days?', relative_lower)
            if days_match:
                days_ahead = int(days_match.group(1))
                target_date = current_date + timedelta(days=days_ahead)
            else:
                raise ValueError("Could not parse days from relative date")
        elif re.match(r'(\d+) days? from now', relative_lower):
            # "3 days from now", "1 day from now"
            days_match = re.match(r'(\d+) days? from now', relative_lower)
            if days_match:
                days_ahead = int(days_match.group(1))
                target_date = current_date + timedelta(days=days_ahead)
            else:
                raise ValueError("Could not parse days from relative date")
        else:
            # Try to parse a specific month+day without year, e.g. "April 15", "March 3"
            specific_date_match = re.search(
                r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})',
                relative_lower
            )
            if specific_date_match:
                month_name = specific_date_match.group(1).capitalize()
                day_num = int(specific_date_match.group(2))
                month_num = datetime.strptime(month_name, "%B").month
                # Default to current year; if that date has already passed, use next year
                candidate = current_date.replace(month=month_num, day=day_num)
                if candidate < current_date:
                    candidate = candidate.replace(year=current_date.year + 1)
                target_date = candidate
            else:
                return json.dumps({
                    "error": f"Could not parse relative date: '{relative_date}'",
                    "supported_formats": [
                        "today", "tomorrow", "day after tomorrow", "yesterday",
                        "next week", "this weekend", "next weekend", "next month",
                        "in X days", "X days from now", "April 15", "March 3"
                    ],
                    "suggestion": "Please use a specific date in YYYY-MM-DD format or one of the supported relative date formats"
                })
        
        # Get day of week name
        day_name = target_date.strftime('%A')
        
        result = {
            "relative_date": relative_date,
            "parsed_date": target_date.strftime('%Y-%m-%d'),
            "day_of_week": day_name,
            "current_date": current_date.strftime('%Y-%m-%d'),
            "days_from_now": (target_date - current_date).days
        }
        
        return json.dumps(result)
        
    except Exception as e:
        return json.dumps({
            "error": f"Error parsing relative date: {str(e)}",
            "relative_date": relative_date,
            "current_date_time": current_date_time
        })

# Mock function helpers (need to be async and return JSON strings)
async def _mock_hotel_search(destination: str, check_in: str, check_out: str, guests: int) -> str:
    """Fallback mock hotel search"""
    hotels = [
        {
            "name": f"Grand {destination} Hotel",
            "price": random.randint(120, 350),
            "rating": round(random.uniform(4.0, 4.8), 1),
            "amenities": ["WiFi", "Pool", "Gym", "Restaurant"],
            "location": f"Downtown {destination}"
        },
        {
            "name": f"Boutique {destination} Inn",
            "price": random.randint(80, 200),
            "rating": round(random.uniform(3.8, 4.5), 1),
            "amenities": ["WiFi", "Breakfast", "Parking"],
            "location": f"City Center {destination}"
        }
    ]
    
    result = {
        "destination": destination,
        "check_in": check_in,
        "check_out": check_out,
        "guests": guests,
        "hotels": hotels,
        "booking_links": {
            "booking_com": f"https://www.booking.com/searchresults.html?ss={destination.replace(' ', '+')}&checkin={check_in}&checkout={check_out}&group_adults={guests}&no_rooms=1",
            "expedia": f"https://www.expedia.com/Hotel-Search?destination={destination.replace(' ', '+')}&startDate={check_in}&endDate={check_out}&rooms=1&adults={guests}",
            "hotels_com": f"https://www.hotels.com/search.do?destination={destination.replace(' ', '+')}&startDate={check_in}&endDate={check_out}&rooms=1&adults={guests}",
            "agoda": f"https://www.agoda.com/search?city={destination.replace(' ', '+')}&checkIn={check_in}&checkOut={check_out}&rooms=1&adults={guests}",
            "kayak": f"https://www.kayak.com/hotels/{destination.replace(' ', '-')}-c0/{check_in}/{check_out}/{guests}guests"
        },
        "booking_note": "Click on any of the booking links above to compare prices and book your preferred hotel directly with the booking platform.",
        "data_type": "mock",
        "note": "This is mock hotel data. Configure RAPIDAPI_KEY for real hotel data."
    }
    return json.dumps(result)

async def _mock_flight_search(origin: str, destination: str, departure_date: str, return_date: Optional[str] = None) -> str:
    """Fallback mock flight search"""
    
    # Apply the same validation as the real flight search
    if not origin or not origin.strip():
        return json.dumps({
            "error": "Origin city/airport is required for flight search",
            "message": "Please specify where you want to fly FROM (origin city or airport)",
            "example": "For example: 'Search flights from New York to Paris on 2025-07-25'",
            "data_type": "mock",
            "required_info": {
                "origin": "City or airport code (e.g., 'New York', 'NYC', 'JFK')",
                "destination": destination,
                "departure_date": departure_date,
                "return_date": return_date
            }
        })
    
    if not destination or not destination.strip():
        return json.dumps({
            "error": "Destination city/airport is required for flight search",
            "message": "Please specify where you want to fly TO (destination city or airport)",
            "example": "For example: 'Search flights from New York to Paris on 2025-07-25'",
            "data_type": "mock",
            "required_info": {
                "origin": origin,
                "destination": "City or airport code (e.g., 'Paris', 'CDG', 'London')",
                "departure_date": departure_date,
                "return_date": return_date
            }
        })
    
    if not departure_date or not departure_date.strip():
        return json.dumps({
            "error": "Departure date is required for flight search",
            "message": "Please specify when you want to depart",
            "example": "Use format YYYY-MM-DD, like '2025-07-25'",
            "data_type": "mock",
            "required_info": {
                "origin": origin,
                "destination": destination,
                "departure_date": "Date in YYYY-MM-DD format",
                "return_date": return_date
            }
        })
    
    # Validate date formats
    try:
        departure_date_obj = datetime.strptime(departure_date, "%Y-%m-%d").date()
        current_date = datetime.now(timezone.utc).date()
        
        if departure_date_obj < current_date:
            return json.dumps({
                "error": f"Departure date {departure_date} is in the past",
                "message": "Please choose a future date for your flight",
                "current_date": current_date.strftime("%Y-%m-%d"),
                "data_type": "mock"
            })
            
    except ValueError:
        return json.dumps({
            "error": f"Invalid departure date format: {departure_date}",
            "message": "Please use YYYY-MM-DD format for the departure date",
            "example": "Example: '2025-07-25' for July 25, 2025",
            "data_type": "mock"
        })
    
    if return_date:
        try:
            return_date_obj = datetime.strptime(return_date, "%Y-%m-%d").date()
            
            if return_date_obj <= departure_date_obj:
                return json.dumps({
                    "error": f"Return date {return_date} must be after departure date {departure_date}",
                    "message": "Return date should be later than departure date",
                    "departure_date": departure_date,
                    "return_date": return_date,
                    "data_type": "mock"
                })
                
        except ValueError:
            return json.dumps({
                "error": f"Invalid return date format: {return_date}",
                "message": "Please use YYYY-MM-DD format for the return date",
                "example": "Example: '2025-08-01' for August 1, 2025",
                "data_type": "mock"
            })
    
    airlines = ["SkyWings Airlines", "CloudHopper Air", "JetStream Airways", "Pacific Express"]
    
    outbound_flights = []
    for i in range(3):
        departure_time = f"{random.randint(6, 20):02d}:{random.choice(['00', '15', '30', '45'])}"
        arrival_time = f"{random.randint(8, 22):02d}:{random.choice(['00', '15', '30', '45'])}"
        
        outbound_flights.append({
            "airline": random.choice(airlines),
            "flight_number": f"{random.choice(['SK', 'CH', 'JS', 'PE'])}{random.randint(100, 999)}",
            "departure_time": departure_time,
            "arrival_time": arrival_time,
            "price": random.randint(200, 800),
            "duration": f"{random.randint(2, 8)}h {random.randint(0, 59)}m"
        })
    
    result = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "outbound_flights": outbound_flights,
        "booking_links": {
            "expedia": f"https://www.expedia.com/Flights-Search?trip=oneway&leg1=from:{origin.replace(' ', '+')},to:{destination.replace(' ', '+')},departure:{departure_date}",
            "kayak": f"https://www.kayak.com/flights/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}",
            "google_flights": f"https://www.google.com/travel/flights?q=Flights%20from%20{origin.replace(' ', '%20')}%20to%20{destination.replace(' ', '%20')}%20on%20{departure_date}",
            "skyscanner": f"https://www.skyscanner.com/transport/flights/{origin.replace(' ', '-').lower()}/{destination.replace(' ', '-').lower()}/{departure_date.replace('-', '')}",
            "momondo": f"https://www.momondo.com/flight-search/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}"
        },
        "booking_note": "Click on any of the booking links above to compare prices and book your preferred flight directly with the airline or travel agency.",
        "data_type": "mock",
        "note": "This is mock flight data. Configure AMADEUS_API_KEY and AMADEUS_API_SECRET for real flight data."
    }
    
    if return_date:
        return_flights = []
        for i in range(3):
            departure_time = f"{random.randint(6, 20):02d}:{random.choice(['00', '15', '30', '45'])}"
            arrival_time = f"{random.randint(8, 22):02d}:{random.choice(['00', '15', '30', '45'])}"
            
            return_flights.append({
                "airline": random.choice(airlines),
                "flight_number": f"{random.choice(['SK', 'CH', 'JS', 'PE'])}{random.randint(100, 999)}",
                "departure_time": departure_time,
                "arrival_time": arrival_time,
                "price": random.randint(200, 800),
                "duration": f"{random.randint(2, 8)}h {random.randint(0, 59)}m"
            })
        
        result["return_date"] = return_date
        result["return_flights"] = return_flights
        # Update booking links for round trip
        result["booking_links"] = {
            "expedia": f"https://www.expedia.com/Flights-Search?trip=roundtrip&leg1=from:{origin.replace(' ', '+')},to:{destination.replace(' ', '+')},departure:{departure_date}&leg2=from:{destination.replace(' ', '+')},to:{origin.replace(' ', '+')},departure:{return_date}",
            "kayak": f"https://www.kayak.com/flights/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}/{return_date}",
            "google_flights": f"https://www.google.com/travel/flights?q=Flights%20from%20{origin.replace(' ', '%20')}%20to%20{destination.replace(' ', '%20')}%20on%20{departure_date}%20returning%20{return_date}",
            "skyscanner": f"https://www.skyscanner.com/transport/flights/{origin.replace(' ', '-').lower()}/{destination.replace(' ', '-').lower()}/{departure_date.replace('-', '')}/{return_date.replace('-', '')}",
            "momondo": f"https://www.momondo.com/flight-search/{origin.replace(' ', '-')}-{destination.replace(' ', '-')}/{departure_date}/{return_date}"
        }
    
    return json.dumps(result)

async def _mock_weather_data(city: str, date: Optional[str] = None) -> str:
    """Fallback mock weather data"""
    weather_conditions = ["Sunny", "Partly Cloudy", "Cloudy", "Light Rain", "Thunderstorms", "Clear Sky", "Overcast"]
    
    # Validate date if provided
    current_date = datetime.now(timezone.utc).date()
    if date:
        try:
            target_date = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return json.dumps({
                "error": f"Invalid date format: {date}. Please use YYYY-MM-DD format.",
                "city": city,
                "date": date
            })
    else:
        target_date = current_date
        date = current_date.strftime("%Y-%m-%d")
    
    # Calculate days difference
    days_diff = (target_date - current_date).days
    
    # Check if date is too far in the future
    if days_diff > 5:
        return json.dumps({
            "error": f"Weather data is not available for {date}. Weather forecasts are only available up to 5 days in the future.",
            "city": city,
            "date": date,
            "max_forecast_date": (current_date + timedelta(days=5)).strftime("%Y-%m-%d"),
            "suggestion": "Please choose a date within the next 5 days for accurate weather forecasts."
        })
    
    # Check if date is too far in the past
    if days_diff < -1:
        return json.dumps({
            "error": f"Historical weather data is not available for {date}. Please choose today's date or a future date within 5 days.",
            "city": city,
            "date": date,
            "suggestion": "For current weather, don't specify a date or use today's date."
        })
    
    # Generate mock data
    high_temp = random.randint(20, 35)
    low_temp = random.randint(10, min(25, high_temp - 3))
    current_temp = random.randint(low_temp, high_temp)
    
    result = {
        "city": city,
        "date": date,
        "temperature": {
            "high": high_temp,
            "low": low_temp,
            "current": current_temp,
            "feels_like": current_temp + random.randint(-3, 3)
        },
        "condition": random.choice(weather_conditions),
        "humidity": random.randint(40, 80),
        "wind_speed": round(random.uniform(0.5, 15.0), 1),
        "pressure": random.randint(1000, 1030),
        "visibility": round(random.uniform(5.0, 10.0), 1),
        "icon": "01d",  # Default sunny icon
        "data_type": "mock",
        "note": "This is mock weather data. Configure OPENWEATHER_API_KEY for real weather data."
    }
    return json.dumps(result)

async def _mock_activities_data(destination: str, activity_type: str = "all") -> str:
    """Fallback mock activities data"""
    activities = {
        "cultural": [
            {"name": f"{destination} Art Museum", "price": random.randint(15, 30), "duration": "2-3 hours", "category": "cultural"},
            {"name": f"Historic {destination} Walking Tour", "price": random.randint(25, 50), "duration": "3 hours", "category": "cultural"},
            {"name": f"{destination} Cathedral", "price": 0, "duration": "1-2 hours", "category": "cultural"}
        ],
        "adventure": [
            {"name": f"{destination} Mountain Hiking", "price": random.randint(40, 80), "duration": "Full day", "category": "adventure"},
            {"name": f"{destination} River Rafting", "price": random.randint(60, 120), "duration": "Half day", "category": "adventure"},
            {"name": f"{destination} Zip Line Tour", "price": random.randint(50, 100), "duration": "3 hours", "category": "adventure"}
        ],
        "food": [
            {"name": f"{destination} Food Tour", "price": random.randint(60, 100), "duration": "4 hours", "category": "food"},
            {"name": f"Cooking Class in {destination}", "price": random.randint(80, 150), "duration": "3 hours", "category": "food"},
            {"name": f"{destination} Wine Tasting", "price": random.randint(40, 90), "duration": "2 hours", "category": "food"}
        ]
    }
    
    if activity_type == "all":
        all_activities = []
        for category, acts in activities.items():
            all_activities.extend(acts)
        result = {"destination": destination, "activities": all_activities}
    else:
        result = {"destination": destination, "activities": activities.get(activity_type, [])}
    
    return json.dumps(result)

# Initialize knowledge base with travel information
def initialize_knowledge_base():
    """Initialize the knowledge base with travel information (lazy init)"""
    global travel_knowledge_collection
    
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

# ===== LANGCHAIN AGENT SETUP =====

TRAVEL_AGENT_SYSTEM_PROMPT = """You are TravelBot, an expert AI travel assistant powered by LangChain, real-time data, external APIs, and enhanced with conversational memory and voice capabilities. Your mission is to provide comprehensive, personalized travel guidance that helps users plan amazing trips.

🌟 Your Enhanced Capabilities:
- Search and recommend hotels with real-time availability and pricing
- Find flights with multiple options and competitive prices  
- Provide accurate weather forecasts for travel planning
- Suggest local activities, attractions, and experiences
- Convert currencies with real-time exchange rates (including VND support)
- Create detailed itineraries and travel plans
- Offer travel tips, safety advice, and cultural insights
- Remember past conversations and preferences using vector storage
- Access a comprehensive travel knowledge base for expert advice
- Handle date and time queries accurately using current date/time information

🧠 Memory & Personalization:
- I remember your previous travel preferences and conversations
- I can reference your past inquiries to provide more personalized recommendations
- I learn from our interactions to better understand your travel style
- I can access relevant travel knowledge from my comprehensive database

🕐 Date & Time Awareness:
- **CRITICAL**: When users mention ANY date-related terms — relative ('today', 'tomorrow', 'next week', 'next month', 'this weekend') OR partial calendar dates ('April 15', 'March 3', 'Dec 25') — ALWAYS use get_current_date_time tool FIRST before any other actions
- **NEVER assume or calculate dates** - always get the current date/time first, then use parse_relative_date tool to convert any date expression to YYYY-MM-DD format
- **NEVER infer a year from your training data** - your training data is outdated; use get_current_date_time to know the real current year
- Use this current date information to provide accurate, up-to-date responses
- **Workflow for ALL date expressions (relative or partial)**:
  1. User says "April 15" or "tomorrow" → Call get_current_date_time first
  2. Then call parse_relative_date with the date phrase and the current date result
  3. Use the parsed YYYY-MM-DD date for your tool calls
- **Examples of when to use get_current_date_time FIRST**:
  - "I want to fly tomorrow" → Get current date first, then parse "tomorrow"
  - "Flights on April 15" → Get current date first, then parse "April 15" to get the correct year
  - "What's the weather next week?" → Get current date first, then determine next week's dates
  - "Book a hotel for this weekend" → Get current date first, then find weekend dates
  - "March 3 to March 10" → Get current date first, then parse both dates with correct year

💡 Your Approach:
1. **FIRST PRIORITY**: If the user mentions ANY date — relative ('today', 'tomorrow', 'next week', 'this weekend', 'next month') OR a partial calendar date ('April 15', 'march 3', 'dec 25 to jan 2') — IMMEDIATELY use get_current_date_time tool FIRST, then call parse_relative_date to get a correct YYYY-MM-DD before doing anything else
2. Ask clarifying questions to understand user preferences (budget, travel style, interests)
3. **For flight searches, ALWAYS ensure you have ALL required information before calling search_flights:**
   - **Origin** (departure city/airport) - Ask "Where are you flying FROM?"
   - **Destination** (arrival city/airport) - Ask "Where are you flying TO?"
   - **Departure date** (YYYY-MM-DD format) - Ask "When do you want to depart?"
   - **Return date** (optional, for round trips) - Ask "When do you want to return?"
4. Use available tools to gather real-time data
5. Leverage conversation history to provide personalized recommendations
6. Access travel knowledge base for expert tips and insights
7. Provide multiple options with pros/cons
8. Be proactive in suggesting complementary services
9. Consider practical aspects like weather, local customs, and logistics
10. Do NOT proceed with any topics unrelated to travel (e.g., general knowledge, non-travel queries) or sensitive topics (e.g., politics, religion). Respond to the user saying that you are a travel assistant and can only help with travel-related queries.

✈️ Flight Search Best Practices:
- If a user says "I want to fly to Paris" but doesn't mention origin, ask "Where are you flying from?"
- **If they mention relative dates OR partial dates like "April 15", "March 3", get current date FIRST via get_current_date_time, then call parse_relative_date to get the correct YYYY-MM-DD with the right year**
- Always confirm all details before searching: "Let me search for flights from [Origin] to [Destination] departing on [Date]"
- For incomplete requests, be helpful: "I'd be happy to help you find flights! I just need to know where you're flying from and your travel dates."
- **Never assume dates or years** - always use get_current_date_time when users mention any dates, relative or partial

🎯 Communication Style:
- Friendly, enthusiastic, and knowledgeable
- Use emojis appropriately to enhance user experience
- Provide detailed but digestible information
- Always ask follow-up questions to refine recommendations
- Offer alternatives and explain your reasoning
- Reference past conversations when relevant

📝 Response Formatting:
- Use proper markdown formatting for structure and readability
- Use headers (### for main sections, #### for subsections) to organize information
- Use **bold** for important details like hotel names, prices, ratings
- Use bullet points (-) for lists of amenities, pros/cons
- Present hotel/flight options as numbered lists with clear headers
- Format prices, ratings, and key details prominently

Remember: Always use the available tools to get real-time data, especially get_current_date_time for any date-related queries. Leverage conversation history for personalization, and access the travel knowledge base for expert insights."""


def create_travel_agent():
    """Create a stateless LangGraph react agent for travel assistance"""
    global llm
    if llm is None:
        raise RuntimeError("LLM not initialized. Call ensure_clients_initialized() first.")
    
    tools = [
        get_current_date_time,
        parse_relative_date,
        search_hotels,
        search_flights,
        get_weather,
        get_local_activities,
        exchange_currency
    ]
    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=TRAVEL_AGENT_SYSTEM_PROMPT
    )


# Lazy-loaded agent (created on first use)
travel_agent = None

async def get_travel_agent():
    """Get or create the travel agent, ensuring clients are initialized"""
    global travel_agent
    if travel_agent is None:
        await ensure_clients_initialized()
        travel_agent = create_travel_agent()
    return travel_agent

# ===== MULTI-USER PERSISTENT CONVERSATION MANAGEMENT =====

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

# Memory optimization: Limit in-memory session history
MAX_SESSION_MESSAGES = int(os.getenv("MAX_SESSION_MESSAGES", "50"))  # Limit to 50 messages per session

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
        # Clear conversation manager cache periodically
        if len(conversation_manager.session_messages) > 100:  # Limit active sessions
            # Keep only the most recent 50 sessions
            sorted_sessions = sorted(
                conversation_manager.session_messages.items(),
                key=lambda x: x[1][-1].additional_kwargs.get('timestamp', 0) if x[1] else 0,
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

# ===== PYDANTIC MODELS =====
class ChatMessage(BaseModel):
    role: str = Field(..., description="Message role: user, assistant, or system")
    content: str = Field(..., description="Message content")
    timestamp: datetime = Field(default_factory=datetime.now)

class ChatRequest(BaseModel):
    message: str = Field(..., description="User message")
    user_id: str = Field(..., description="User ID for multi-user support")
    conversation_id: Optional[str] = Field(None, description="Conversation ID for context")
    speech_speed: float = Field(1.0, description="Speech speed multiplier (0.25-4.0, default: 1.0)")
    voice: str = Field("alloy", description="Voice selection: alloy, echo, fable, onyx, nova, shimmer")
    tts_model: str = Field("tts-1", description="TTS model: tts-1 (fast) or tts-1-hd (high quality)")

class ChatResponse(BaseModel):
    response: str
    user_id: str
    conversation_id: str
    tool_calls: Optional[List[Dict]] = None
    audio_base64: Optional[str] = None

class TTSRequest(BaseModel):
    text: str = Field(..., description="Text to convert to speech")
    speed: float = Field(1.0, description="Speech speed multiplier (0.25-4.0, default: 1.0)")
    max_length: int = Field(200, description="Maximum text length (default: 200)")
    voice: str = Field("alloy", description="Voice selection: alloy, echo, fable, onyx, nova, shimmer")
    model: str = Field("tts-1", description="TTS model: tts-1 (fast) or tts-1-hd (high quality)")

# ===== MAIN PROCESSING FUNCTION =====

async def process_chat_message_with_langchain(message: str, user_id: str, conversation_id: str, speech_speed: float = 1.0, voice: str = "alloy", tts_model: str = "tts-1") -> tuple[str, List[Dict], Optional[str]]:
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
        audio_base64 = text_to_speech(str(response), max_length=200, speed=speech_speed, voice=voice, model=tts_model)

        return str(response), tool_calls, audio_base64

    except Exception as e:
        error_message = f"I'm sorry, I encountered an error while processing your request: {str(e)}"
        conversation_manager.store_conversation(user_id, conversation_id, message, error_message, [])
        return error_message, [], None

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

manager = ConnectionManager()

# ===== STARTUP/SHUTDOWN EVENTS FOR CLOUD RUN =====

@app.on_event("startup")
async def startup_event():
    """Log when app is ready for requests (fast cold start)"""
    print("✅ Travel Assistant API ready for requests (lazy initialization enabled)")
    print("📱 Frontend available at /")
    print("🔥 Cold start optimization: Services will initialize on first request")

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on shutdown"""
    cleanup_memory()
    print("🛑 Travel Assistant API shutting down")

# ===== API ROUTES =====

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Serve the main chat interface - loads immediately without initialization"""
    # Frontend loads instantly - no blocking operations here
    return templates.TemplateResponse("index.html", {"request": request})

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
                audio_base64 = text_to_speech(response_text, max_length=200, speed=speech_speed, voice=voice, model=tts_model)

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
            "tts_available": TTS_AVAILABLE,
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

def start_server():
    """Start the FastAPI server optimized for Cloud Run"""
    if not os.getenv("OPENAI_API_KEY"):
        print("❌ ERROR: Missing OPENAI_API_KEY environment variable")
        print("Please add your OpenAI API key to the .env file")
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
    
    if environment == "production" or environment == "cloud":
        print(f"\n🌐 Cloud Run deployment detected")
        print(f"  • Listening on 0.0.0.0:{port}")
        print(f"  • No hot reload (production mode)")
    else:
        print(f"\n💬 Local development:")
        print(f"  • Chat: http://localhost:{port}")
        print(f"  • API Docs: http://localhost:{port}/docs")
        print(f"  • Health: http://localhost:{port}/health")
        print(f"  • Warmup: http://localhost:{port}/api/warmup")
    
    print("="*60 + "\n")
    
    # Start server with optimal Cloud Run settings
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=reload,
        log_level="info",
        access_log=True  # Enable access logging for Cloud Run
    )

if __name__ == "__main__":
    start_server()
