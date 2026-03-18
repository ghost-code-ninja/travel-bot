"""
Mock fallback data for when APIs are unavailable or fail.
"""

import json
import random
from datetime import datetime, timezone, timedelta
from typing import Optional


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
