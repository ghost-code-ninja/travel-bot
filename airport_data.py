"""
Airport resolution with dynamic API lookup (primary) and offline database fallback.

Lookup order:
  1. OpenStreetMap Nominatim API (free, no key)
  2. Offline CITY_TO_AIRPORT dictionary + fuzzy matching
"""

import difflib
from typing import Optional
import httpx


# Comprehensive offline mapping of city names (and common aliases) to their primary IATA codes.
# Used as the final fallback when all APIs fail or are unreachable.
CITY_TO_AIRPORT = {
    # Vietnam
    "ho chi minh city": "SGN",
    "hcmc": "SGN",
    "saigon": "SGN",
    "hanoi": "HAN",
    "ha noi": "HAN",
    "da nang": "DAD",
    "danang": "DAD",
    "hue": "HUI",
    "nha trang": "CXR",
    "nhatrang": "CXR",
    "dalat": "DLI",
    "da lat": "DLI",
    "can tho": "VCA",
    "cần thơ": "VCA",
    "vung tau": "VCS",
    "phu quoc": "PQC",
    "phú quốc": "PQC",
    "hai phong": "HPH",
    "quy nhon": "UIH",
    "buon ma thuot": "BMV",
    "pleiku": "PXU",
    "vinh": "VII",
    "thanh hoa": "THD",
    "dong hoi": "VDH",

    # Southeast Asia
    "bangkok": "BKK",
    "phuket": "HKT",
    "chiang mai": "CNX",
    "krabi": "KBV",
    "pattaya": "UTP",
    "singapore": "SIN",
    "kuala lumpur": "KUL",
    "penang": "PEN",
    "langkawi": "LGK",
    "kota kinabalu": "BKI",
    "jakarta": "CGK",
    "bali": "DPS",
    "denpasar": "DPS",
    "yogyakarta": "JOG",
    "surabaya": "SUB",
    "lombok": "LOP",
    "manila": "MNL",
    "cebu": "CEB",
    "boracay": "MPH",
    "palawan": "PPS",
    "yangon": "RGN",
    "mandalay": "MDL",
    "phnom penh": "PNH",
    "siem reap": "REP",
    "vientiane": "VTE",
    "luang prabang": "LPQ",
    "bandar seri begawan": "BWN",
    "brunei": "BWN",

    # East Asia
    "tokyo": "NRT",
    "osaka": "KIX",
    "kyoto": "KIX",
    "fukuoka": "FUK",
    "sapporo": "CTS",
    "okinawa": "OKA",
    "nagoya": "NGO",
    "seoul": "ICN",
    "busan": "PUS",
    "jeju": "CJU",
    "taipei": "TPE",
    "taichung": "RMQ",
    "kaohsiung": "KHH",
    "hong kong": "HKG",
    "macau": "MFM",
    "shanghai": "PVG",
    "beijing": "PEK",
    "guangzhou": "CAN",
    "shenzhen": "SZX",
    "chengdu": "CTU",
    "xian": "XIY",
    "hangzhou": "HGH",
    "nanjing": "NKG",
    "wuhan": "WUH",
    "chongqing": "CKG",
    "qingdao": "TAO",
    "xiamen": "XMN",
    "kunming": "KMG",

    # South Asia
    "mumbai": "BOM",
    "delhi": "DEL",
    "new delhi": "DEL",
    "bangalore": "BLR",
    "bengaluru": "BLR",
    "chennai": "MAA",
    "kolkata": "CCU",
    "hyderabad": "HYD",
    "goa": "GOI",
    "jaipur": "JAI",
    "kochi": "COK",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "kathmandu": "KTM",
    "colombo": "CMB",
    "male": "MLE",
    "maldives": "MLE",
    "dhaka": "DAC",
    "karachi": "KHI",
    "lahore": "LHE",
    "islamabad": "ISB",

    # Middle East
    "dubai": "DXB",
    "abu dhabi": "AUH",
    "doha": "DOH",
    "riyadh": "RUH",
    "jeddah": "JED",
    "kuwait city": "KWI",
    "bahrain": "BAH",
    "muscat": "MCT",
    "tehran": "IKA",
    "tel aviv": "TLV",
    "jerusalem": "TLV",
    "istanbul": "IST",
    "antalya": "AYT",
    "bodrum": "BJV",
    "cairo": "CAI",
    "sharm el sheikh": "SSH",
    "hurghada": "HRG",
    "luxor": "LXR",
    "amman": "AMM",
    "beirut": "BEY",
    "baghdad": "BGW",

    # Europe
    "london": "LHR",
    "paris": "CDG",
    "amsterdam": "AMS",
    "frankfurt": "FRA",
    "munich": "MUC",
    "berlin": "BER",
    "rome": "FCO",
    "milan": "MXP",
    "venice": "VCE",
    "madrid": "MAD",
    "barcelona": "BCN",
    "lisbon": "LIS",
    "vienna": "VIE",
    "zurich": "ZRH",
    "geneva": "GVA",
    "brussels": "BRU",
    "prague": "PRG",
    "budapest": "BUD",
    "warsaw": "WAW",
    "krakow": "KRK",
    "athens": "ATH",
    "dublin": "DUB",
    "edinburgh": "EDI",
    "manchester": "MAN",
    "copenhagen": "CPH",
    "oslo": "OSL",
    "stockholm": "ARN",
    "helsinki": "HEL",
    "moscow": "SVO",
    "saint petersburg": "LED",
    "kiev": "KBP",
    "kyiv": "KBP",
    "bucharest": "OTP",
    "sofia": "SOF",
    "zagreb": "ZAG",
    "belgrade": "BEG",
    "ljubljana": "LJU",
    "bratislava": "BTS",
    "tallinn": "TLL",
    "riga": "RIX",
    "vilnius": "VNO",
    "reykjavik": "KEF",
    "malta": "MLA",
    "valletta": "MLA",
    "nicosia": "LCA",
    "cyprus": "LCA",
    "porto": "OPO",
    "seville": "SVQ",
    "naples": "NAP",
    "florence": "FLR",
    "bologna": "BLQ",
    "turin": "TRN",
    "genoa": "GOA",
    "palermo": "PMO",
    "catania": "CTA",
    "santorini": "JTR",
    "mykonos": "JMK",
    "crete": "HER",
    "rhodes": "RHO",
    "corfu": "CFU",
    "split": "SPU",
    "dubrovnik": "DBV",
    "nice": "NCE",
    "lyon": "LYS",
    "marseille": "MRS",
    "toulouse": "TLS",
    "bordeaux": "BOD",
    "nantes": "NTE",
    "strasbourg": "SXB",
    "montpellier": "MPL",
    "biarritz": "BIQ",
    "alicante": "ALC",
    "malaga": "AGP",
    "granada": "GRX",
    "valencia": "VLC",
    "bilbao": "BIO",
    "ibiza": "IBZ",
    "mallorca": "PMI",
    "menorca": "MAH",
    "tenerife": "TFS",
    "gran canaria": "LPA",
    "lanzarote": "ACE",
    "madeira": "FNC",
    "azores": "PDL",
    "salzburg": "SZG",
    "innsbruck": "INN",
    "graz": "GRZ",
    "basel": "BSL",
    "lausanne": "GVA",
    "luxembourg": "LUX",
    "monaco": "NCE",

    # North America
    "new york": "JFK",
    "ny": "JFK",
    "nyc": "JFK",
    "los angeles": "LAX",
    "la": "LAX",
    "chicago": "ORD",
    "san francisco": "SFO",
    "boston": "BOS",
    "washington dc": "DCA",
    "washington": "DCA",
    "dc": "DCA",
    "miami": "MIA",
    "las vegas": "LAS",
    "seattle": "SEA",
    "denver": "DEN",
    "atlanta": "ATL",
    "dallas": "DFW",
    "houston": "IAH",
    "philadelphia": "PHL",
    "phoenix": "PHX",
    "san diego": "SAN",
    "austin": "AUS",
    "nashville": "BNA",
    "new orleans": "MSY",
    "portland": "PDX",
    "salt lake city": "SLC",
    "minneapolis": "MSP",
    "detroit": "DTW",
    "tampa": "TPA",
    "orlando": "MCO",
    "honolulu": "HNL",
    "anchorage": "ANC",
    "toronto": "YYZ",
    "vancouver": "YVR",
    "montreal": "YUL",
    "calgary": "YYC",
    "edmonton": "YEG",
    "ottawa": "YOW",
    "quebec city": "YQB",
    "halifax": "YHZ",
    "winnipeg": "YWG",
    "victoria": "YYJ",
    "kelowna": "YLW",
    "mexico city": "MEX",
    "cancun": "CUN",
    "guadalajara": "GDL",
    "puerto vallarta": "PVR",
    "los cabos": "SJD",
    "tulum": "CUN",
    "playa del carmen": "CUN",
    "cozumel": "CZM",
    "merida": "MID",
    "oaxaca": "OAX",
    "cabo san lucas": "SJD",

    # Central & South America
    "panama city": "PTY",
    "san jose": "SJO",
    "san jose costa rica": "SJO",
    "cartagena": "CTG",
    "medellin": "MDE",
    "bogota": "BOG",
    "lima": "LIM",
    "cusco": "CUZ",
    "quito": "UIO",
    "guayaquil": "GYE",
    "santiago": "SCL",
    "buenos aires": "EZE",
    "rio de janeiro": "GIG",
    "sao paulo": "GRU",
    "brasilia": "BSB",
    "salvador": "SSA",
    "recife": "REC",
    "fortaleza": "FOR",
    "manaus": "MAO",
    "caracas": "CCS",
    "montevideo": "MVD",
    "asuncion": "ASU",
    "la paz": "LPB",
    "santa cruz": "VVI",
    "havana": "HAV",
    "varadero": "VRA",
    "santo domingo": "SDQ",
    "punta cana": "PUJ",
    "jamaica": "MBJ",
    "montego bay": "MBJ",
    "kingston": "KIN",
    "barbados": "BGI",
    "trinidad": "POS",
    "aruba": "AUA",
    "curacao": "CUR",
    "bonaire": "BON",
    "antigua": "ANU",
    "grenada": "GND",
    "saint lucia": "UVF",
    "st lucia": "UVF",
    "cayman islands": "GCM",
    "turks and caicos": "PLS",
    "nassau": "NAS",
    "bermuda": "BDA",
    "belize": "BZE",
    "roatan": "RTB",
    "iguazu": "IGR",
    "easter island": "IPC",
    "patagonia": "FTE",
    "el calafate": "FTE",
    "ushuaia": "USH",
    "galapagos": "GPS",
    "machu picchu": "CUZ",

    # Oceania
    "sydney": "SYD",
    "melbourne": "MEL",
    "brisbane": "BNE",
    "perth": "PER",
    "adelaide": "ADL",
    "cairns": "CNS",
    "gold coast": "OOL",
    "darwin": "DRW",
    "hobart": "HBA",
    "canberra": "CBR",
    "auckland": "AKL",
    "wellington": "WLG",
    "christchurch": "CHC",
    "queenstown": "ZQN",
    "fiji": "NAN",
    "nadi": "NAN",
    "suva": "SUV",
    "tahiti": "PPT",
    "bora bora": "BOB",
    "moorea": "PPT",
    "new caledonia": "NOU",
    "vanuatu": "VLI",
    "samoa": "APW",
    "tonga": "TBU",
    "cook islands": "RAR",
    "guam": "GUM",
    "saipan": "SPN",
    "palau": "ROR",
    "port moresby": "POM",
    "papua new guinea": "POM",
    "solomon islands": "HIR",

    # Africa
    "cape town": "CPT",
    "johannesburg": "JNB",
    "durban": "DUR",
    "pretoria": "JNB",
    "casablanca": "CMN",
    "marrakech": "RAK",
    "fes": "FEZ",
    "agadir": "AGA",
    "tunis": "TUN",
    "algiers": "ALG",
    "cairo": "CAI",
    "alexandria": "HBE",
    "addis ababa": "ADD",
    "nairobi": "NBO",
    "mombasa": "MBA",
    "zanzibar": "ZNZ",
    "dar es salaam": "DAR",
    "kilimanjaro": "JRO",
    "arusha": "ARK",
    "victoria falls": "VFA",
    "harare": "HRE",
    "lusaka": "LUN",
    "lagos": "LOS",
    "abuja": "ABV",
    "accra": "ACC",
    "dakar": "DSS",
    "banjul": "BJL",
    "freetown": "FNA",
    "monrovia": "ROB",
    "luanda": "LAD",
    "windhoek": "WDH",
    "gaborone": "GBE",
    "mahe": "SEZ",
    "seychelles": "SEZ",
    "mauritius": "MRU",
    "antananarivo": "TNR",
    "reunion": "RUN",
    "mayotte": "DZA",
    "kampala": "EBB",
    "kigali": "KGL",
    "entebbe": "EBB",
    "bujumbura": "BJM",

    # Russia & CIS
    "saint petersburg": "LED",
    "novosibirsk": "OVB",
    "yekaterinburg": "SVX",
    "vladivostok": "VVO",
    "sochi": "AER",
    "kazan": "KZN",
    "minsk": "MSQ",
    "almaty": "ALA",
    "astana": "NQZ",
    "tashkent": "TAS",
    "samarkand": "SKD",
    "baku": "GYD",
    "tbilisi": "TBS",
    "yerevan": "EVN",
    "bishkek": "FRU",
    "dushanbe": "DYU",
    "ashgabat": "ASB",

    # Popular resort / island destinations
    "koh samui": "USM",
    "samui": "USM",
    "hua hin": "HHQ",
    "maui": "OGG",
    "kauai": "LIH",
    "big island": "KOA",
    "kona": "KOA",
}


async def _lookup_nominatim(city_name: str) -> Optional[str]:
    """Try OpenStreetMap Nominatim API for airport lookup. Returns IATA code or None."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": f"airport {city_name}",
                    "format": "json",
                    "limit": 5,
                    "accept-language": "en",
                },
                headers={"User-Agent": "TravelBot/1.0"},
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                for item in data:
                    display = item.get("display_name", "").lower()
                    # Heuristic: look for known IATA-code-like patterns in the name
                    # and cross-reference with our offline DB
                    for key, code in CITY_TO_AIRPORT.items():
                        if key in display or key in city_name.lower():
                            # Only return if the result is actually an airport
                            if "airport" in display or "aeroport" in display:
                                return code
    except Exception as e:
        print(f"Nominatim airport lookup failed for '{city_name}': {e}")
    return None


def _lookup_offline(city_name: str) -> str:
    """Offline dictionary lookup with fuzzy matching. Always returns a code or raises."""
    normalized = city_name.strip()
    key = normalized.lower()

    # Already a 3-letter IATA code?
    if len(key) == 3 and key.isalpha():
        return key.upper()

    # Exact match?
    if key in CITY_TO_AIRPORT:
        return CITY_TO_AIRPORT[key]

    # Fuzzy match
    matches = difflib.get_close_matches(key, CITY_TO_AIRPORT.keys(), n=3, cutoff=0.6)
    if matches:
        best = matches[0]
        ratio = difflib.SequenceMatcher(None, key, best).ratio()
        if ratio >= 0.8:
            return CITY_TO_AIRPORT[best]
        candidates = [f"{m.title()} ({CITY_TO_AIRPORT[m]})" for m in matches]
        raise ValueError(
            f"I couldn't find an exact airport for '{city_name}'. "
            f"Did you mean one of these? {', '.join(candidates)}. "
            f"Please reply with the city name or its 3-letter airport code."
        )

    raise ValueError(
        f"Could not find a valid airport code for '{city_name}'. "
        f"Please provide the IATA airport code (e.g., 'SGN' for Ho Chi Minh City, 'HAN' for Hanoi) "
        f"or a major city name that I can look up."
    )


async def resolve_city_to_airport(city_name: str) -> str:
    """
    Resolve a city name to its primary IATA airport code.

    Resolution order:
      1. OpenStreetMap Nominatim API (free, no key).
      2. Offline CITY_TO_AIRPORT dictionary + fuzzy matching.
    """
    # 1. Try Nominatim (OpenStreetMap)
    code = await _lookup_nominatim(city_name)
    if code:
        return code

    # 2. Fallback to offline database
    return _lookup_offline(city_name)
