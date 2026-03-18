"""
Travel agent tools for hotel search, flights, weather, activities, currency conversion, and date parsing.
"""

import json
import os
import re
from datetime import datetime, timezone, timedelta
from typing import Optional
from langchain_core.tools import tool
import httpx
from amadeus import Client

from mock_data import (
    _mock_hotel_search,
    _mock_weather_data,
    _mock_activities_data,
)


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
            "suggestion": "Please use a specific date in YYYY-MM-DD format or one of the supported relative date formats"
        })
