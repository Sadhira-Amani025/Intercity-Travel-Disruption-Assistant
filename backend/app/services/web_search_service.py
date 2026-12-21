import html as html_lib
import json
import math
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from app.config import get_settings

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
OPEN_API_UA = "TravelAssist-DocMindAI/1.0 (Indian Intercity Travel Disruption Recovery)"
_GEO_CACHE: dict[str, tuple[float, float, str]] = {}
_NOMINATIM_LOCK = threading.Lock()
_LAST_NOMINATIM_TS = 0.0
_CORRIDOR_TRAIN_CACHE: dict[tuple[str, str], tuple[float, list[dict], int, str]] = {}
_CORRIDOR_CACHE_TTL_SEC = 120.0
_TRAIN_NAME_STOP_WORDS = {
    "express",
    "exp",
    "sf",
    "superfast",
    "super",
    "fast",
    "mail",
    "special",
    "spl",
    "passenger",
    "pass",
    "train",
}


def train_names_match(name_a: Optional[str], name_b: Optional[str]) -> bool:
    """Compare two Indian train names while ignoring generic suffixes like Express/SF."""
    a_clean = re.sub(r"[^a-z0-9\s]", " ", (name_a or "").lower()).strip()
    b_clean = re.sub(r"[^a-z0-9\s]", " ", (name_b or "").lower()).strip()
    if not a_clean or not b_clean:
        return False
    a_norm = " ".join(a_clean.split())
    b_norm = " ".join(b_clean.split())
    if a_norm == b_norm:
        return True

    a_core = " ".join(w for w in a_norm.split() if w not in _TRAIN_NAME_STOP_WORDS)
    b_core = " ".join(w for w in b_norm.split() if w not in _TRAIN_NAME_STOP_WORDS)
    if len(a_core) >= 4 and len(b_core) >= 4:
        if a_core == b_core or a_core in b_core or b_core in a_core:
            return True
    return False

FOREIGN_BLOCKED_DOMAINS = (
    "amtrak.com",
    "greyhound.com",
    "flixbus.com",
    "ourbus.com",
    "coachrun.com",
    "wanderu.com",
    "omio.com",
    "megabus.com",
    "peterpanbus.com",
    "nationalrail.co.uk",
    "thetrainline.com",
    "eurail.com",
    "sncf",
    "bahn.de",
    "wikipedia.org",
    "wikivoyage.org",
)

INR_FARE_PATTERN = re.compile(
    r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d{1,2})?)",
    re.I,
)
DURATION_PATTERN = re.compile(
    r"(\d+)\s*(?:hrs?|hours?|h)\s*(?:(\d+)\s*(?:mins?|minutes?|m))?",
    re.I,
)
MINS_ONLY_PATTERN = re.compile(r"(\d+)\s*(?:mins?|minutes?)", re.I)


@dataclass
class CorridorGeoMetrics:
    source_name: str
    destination_name: str
    straight_distance_km: float
    road_distance_km: float
    driving_duration_minutes: int
    data_source: str
    source_lat: float = 0.0
    source_lon: float = 0.0
    dest_lat: float = 0.0
    dest_lon: float = 0.0


INDIAN_AIRPORTS: list[tuple[str, str, str, float, float]] = [
    ("HYD", "Hyderabad", "Rajiv Gandhi Intl Airport (HYD)", 17.2403, 78.4294),
    ("VGA", "Vijayawada", "Vijayawada Airport (VGA)", 16.5304, 80.7968),
    ("TIR", "Tirupati", "Tirupati Airport (TIR)", 13.6325, 79.5433),
    ("VTZ", "Visakhapatnam", "Visakhapatnam Airport (VTZ)", 17.7212, 83.2245),
    ("RJA", "Rajahmundry", "Rajahmundry Airport (RJA)", 17.1104, 81.8182),
    ("CDP", "Kadapa", "Kadapa Airport (CDP)", 14.5100, 78.7728),
    ("BLR", "Bengaluru", "Kempegowda Intl Airport (BLR)", 13.1986, 77.7066),
    ("MAA", "Chennai", "Chennai Intl Airport (MAA)", 12.9941, 80.1709),
    ("DEL", "New Delhi", "Indira Gandhi Intl Airport (DEL)", 28.5562, 77.1000),
    ("BOM", "Mumbai", "Chhatrapati Shivaji Maharaj Intl Airport (BOM)", 19.0896, 72.8656),
    ("CCU", "Kolkata", "Netaji Subhas Chandra Bose Intl Airport (CCU)", 22.6520, 88.4463),
    ("PNQ", "Pune", "Pune Airport (PNQ)", 18.5822, 73.9197),
    ("AMD", "Ahmedabad", "Sardar Vallabhbhai Patel Intl Airport (AMD)", 23.0734, 72.6266),
    ("COK", "Kochi", "Cochin Intl Airport (COK)", 10.1520, 76.4019),
    ("TRV", "Thiruvananthapuram", "Thiruvananthapuram Intl Airport (TRV)", 8.4821, 76.9201),
    ("GOI", "Goa", "Goa Dabolim Airport (GOI)", 15.3808, 73.8314),
    ("JAI", "Jaipur", "Jaipur Intl Airport (JAI)", 26.8242, 75.8122),
    ("LKO", "Lucknow", "Chaudhary Charan Singh Intl Airport (LKO)", 26.7606, 80.8893),
    ("PAT", "Patna", "Jay Prakash Narayan Airport (PAT)", 25.5913, 85.0880),
    ("BBI", "Bhubaneswar", "Biju Patnaik Intl Airport (BBI)", 20.2444, 85.8178),
    ("NAG", "Nagpur", "Dr. Babasaheb Ambedkar Intl Airport (NAG)", 21.0922, 79.0472),
    ("RPR", "Raipur", "Swami Vivekananda Airport (RPR)", 21.1804, 81.7388),
    ("IDR", "Indore", "Devi Ahilyabai Holkar Airport (IDR)", 22.7216, 75.8011),
    ("BHO", "Bhopal", "Raja Bhoj Airport (BHO)", 23.2875, 77.3374),
    ("VNS", "Varanasi", "Lal Bahadur Shastri Intl Airport (VNS)", 25.4524, 82.8593),
    ("IXC", "Chandigarh", "Shaheed Bhagat Singh Intl Airport (IXC)", 30.6735, 76.7885),
    ("GAU", "Guwahati", "Lokpriya Gopinath Bordoloi Intl Airport (GAU)", 26.1061, 91.5859),
    ("CJB", "Coimbatore", "Coimbatore Intl Airport (CJB)", 11.0300, 77.0434),
    ("IXM", "Madurai", "Madurai Airport (IXM)", 9.8345, 78.0934),
    ("TRZ", "Tiruchirappalli", "Tiruchirappalli Intl Airport (TRZ)", 10.7654, 78.7097),
]

INDIAN_TRANSIT_HUBS: list[tuple[str, float, float]] = [
    ("Kazipet / Warangal", 17.9689, 79.5941),
    ("Khammam", 17.2473, 80.1514),
    ("Vijayawada", 16.5062, 80.6480),
    ("Secunderabad", 17.4399, 78.4983),
    ("Guntur", 16.3067, 80.4365),
    ("Ongole", 15.5057, 80.0499),
    ("Nellore", 14.4426, 79.9865),
    ("Renigunta / Tirupati", 13.6373, 79.5129),
    ("Rajahmundry", 17.0005, 81.8040),
    ("Visakhapatnam", 17.6868, 83.2185),
    ("Kurnool", 15.8281, 78.0373),
    ("Bengaluru", 12.9716, 77.5946),
    ("Chennai", 13.0827, 80.2707),
    ("Nagpur", 21.1458, 79.0882),
    ("Pune", 18.5204, 73.8567),
    ("Solapur", 17.6599, 75.9064),
    ("Bhopal", 23.2599, 77.4126),
    ("Jhansi", 25.4484, 78.5685),
    ("Agra", 27.1767, 78.0081),
    ("Vadodara", 22.3072, 73.1812),
    ("Surat", 21.1702, 72.8311),
    ("Patna", 25.5941, 85.1376),
    ("Mughalsarai / Pt. DD Upadhyaya", 25.2838, 83.1168),
    ("Katpadi", 12.9700, 79.1380),
    ("Erode", 11.3410, 77.7172),
]


INDIAN_CITY_ALIASES: dict[str, tuple[float, float, str]] = {
    "hyderabad": (17.3850, 78.4867, "Hyderabad, Telangana, India"),
    "hyderbad": (17.3850, 78.4867, "Hyderabad, Telangana, India"),
    "hyd": (17.3850, 78.4867, "Hyderabad, Telangana, India"),
    "secunderabad": (17.4399, 78.4983, "Secunderabad, Telangana, India"),
    "secunderbad": (17.4399, 78.4983, "Secunderabad, Telangana, India"),
    "sc": (17.4399, 78.4983, "Secunderabad, Telangana, India"),
    "vijayawada": (16.5062, 80.6480, "Vijayawada, Andhra Pradesh, India"),
    "vijaywada": (16.5062, 80.6480, "Vijayawada, Andhra Pradesh, India"),
    "bza": (16.5062, 80.6480, "Vijayawada, Andhra Pradesh, India"),
    "bezawada": (16.5062, 80.6480, "Vijayawada, Andhra Pradesh, India"),
    "tirupati": (13.6288, 79.4192, "Tirupati, Andhra Pradesh, India"),
    "tirupathi": (13.6288, 79.4192, "Tirupati, Andhra Pradesh, India"),
    "thirupati": (13.6288, 79.4192, "Tirupati, Andhra Pradesh, India"),
    "tpty": (13.6288, 79.4192, "Tirupati, Andhra Pradesh, India"),
    "chirala": (15.8239, 80.3522, "Chirala, Andhra Pradesh, India"),
    "jammikunta": (18.2882, 79.4735, "Jammikunta, Telangana, India"),
    "kazipet": (17.9784, 79.5063, "Kazipet, Telangana, India"),
    "warangal": (17.9689, 79.5941, "Warangal, Telangana, India"),
    "khammam": (17.2473, 80.1514, "Khammam, Telangana, India"),
    "guntur": (16.3067, 80.4365, "Guntur, Andhra Pradesh, India"),
    "tenali": (16.2430, 80.6400, "Tenali, Andhra Pradesh, India"),
    "ongole": (15.5057, 80.0499, "Ongole, Andhra Pradesh, India"),
    "nellore": (14.4426, 79.9865, "Nellore, Andhra Pradesh, India"),
    "gudur": (14.1487, 79.8504, "Gudur, Andhra Pradesh, India"),
    "kavali": (14.9132, 79.9944, "Kavali, Andhra Pradesh, India"),
    "eluru": (16.7107, 81.0952, "Eluru, Andhra Pradesh, India"),
    "bhimavaram": (16.5449, 81.5212, "Bhimavaram, Andhra Pradesh, India"),
    "tadepalligudem": (16.8146, 81.5271, "Tadepalligudem, Andhra Pradesh, India"),
    "renigunta": (13.6373, 79.5129, "Renigunta, Andhra Pradesh, India"),
    "rajahmundry": (17.0005, 81.8040, "Rajahmundry, Andhra Pradesh, India"),
    "visakhapatnam": (17.6868, 83.2185, "Visakhapatnam, Andhra Pradesh, India"),
    "vizag": (17.6868, 83.2185, "Visakhapatnam, Andhra Pradesh, India"),
    "kurnool": (15.8281, 78.0373, "Kurnool, Andhra Pradesh, India"),
    "kadapa": (14.4673, 78.8242, "Kadapa, Andhra Pradesh, India"),
    "anantapur": (14.6819, 77.6006, "Anantapur, Andhra Pradesh, India"),
    "guntakal": (15.1661, 77.3693, "Guntakal, Andhra Pradesh, India"),
    "nandyal": (15.4777, 78.4836, "Nandyal, Andhra Pradesh, India"),
    "karimnagar": (18.4386, 79.1288, "Karimnagar, Telangana, India"),
    "nizamabad": (18.6725, 78.0941, "Nizamabad, Telangana, India"),
    "nalgonda": (17.0575, 79.2684, "Nalgonda, Telangana, India"),
    "miryalaguda": (16.8726, 79.5661, "Miryalaguda, Telangana, India"),
    "suryapet": (17.1314, 79.6336, "Suryapet, Telangana, India"),
    "mahabubnagar": (16.7488, 78.0035, "Mahabubnagar, Telangana, India"),
    "mancherial": (18.8714, 79.4443, "Mancherial, Telangana, India"),
    "ramagundam": (18.7550, 79.4740, "Ramagundam, Telangana, India"),
    "peddapalli": (18.6134, 79.3742, "Peddapalli, Telangana, India"),
    "kothagudem": (17.5513, 80.6197, "Kothagudem, Telangana, India"),
    "adilabad": (19.6641, 78.5320, "Adilabad, Telangana, India"),
    "nanded": (19.1383, 77.3210, "Nanded, Maharashtra, India"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru, Karnataka, India"),
    "bangalore": (12.9716, 77.5946, "Bengaluru, Karnataka, India"),
    "mysuru": (12.2958, 76.6394, "Mysuru, Karnataka, India"),
    "mysore": (12.2958, 76.6394, "Mysuru, Karnataka, India"),
    "hubballi": (15.3647, 75.1240, "Hubballi, Karnataka, India"),
    "hubli": (15.3647, 75.1240, "Hubballi, Karnataka, India"),
    "chennai": (13.0827, 80.2707, "Chennai, Tamil Nadu, India"),
    "katpadi": (12.9700, 79.1380, "Katpadi, Tamil Nadu, India"),
    "madurai": (9.9252, 78.1198, "Madurai, Tamil Nadu, India"),
    "coimbatore": (11.0168, 76.9558, "Coimbatore, Tamil Nadu, India"),
    "trichy": (10.7905, 78.7047, "Tiruchirappalli, Tamil Nadu, India"),
    "salem": (11.6643, 78.1460, "Salem, Tamil Nadu, India"),
    "mumbai": (19.0760, 72.8777, "Mumbai, Maharashtra, India"),
    "pune": (18.5204, 73.8567, "Pune, Maharashtra, India"),
    "nagpur": (21.1458, 79.0882, "Nagpur, Maharashtra, India"),
    "solapur": (17.6599, 75.9064, "Solapur, Maharashtra, India"),
    "aurangabad": (19.8762, 75.3433, "Chhatrapati Sambhajinagar, Maharashtra, India"),
    "delhi": (28.6139, 77.2090, "New Delhi, India"),
    "new delhi": (28.6139, 77.2090, "New Delhi, India"),
    "kolkata": (22.5726, 88.3639, "Kolkata, West Bengal, India"),
    "howrah": (22.5958, 88.2636, "Howrah, West Bengal, India"),
    "bhopal": (23.2599, 77.4126, "Bhopal, Madhya Pradesh, India"),
    "indore": (22.7196, 75.8577, "Indore, Madhya Pradesh, India"),
    "jhansi": (25.4484, 78.5685, "Jhansi, Uttar Pradesh, India"),
    "agra": (27.1767, 78.0081, "Agra, Uttar Pradesh, India"),
    "kanpur": (26.4499, 80.3319, "Kanpur, Uttar Pradesh, India"),
    "lucknow": (26.8467, 80.9462, "Lucknow, Uttar Pradesh, India"),
    "varanasi": (25.3176, 82.9739, "Varanasi, Uttar Pradesh, India"),
    "prayagraj": (25.4358, 81.8463, "Prayagraj, Uttar Pradesh, India"),
    "ahmedabad": (23.0225, 72.5714, "Ahmedabad, Gujarat, India"),
    "surat": (21.1702, 72.8311, "Surat, Gujarat, India"),
    "vadodara": (22.3072, 73.1812, "Vadodara, Gujarat, India"),
    "jaipur": (26.9124, 75.7873, "Jaipur, Rajasthan, India"),
    "patna": (25.5941, 85.1376, "Patna, Bihar, India"),
    "ranchi": (23.3441, 85.3096, "Ranchi, Jharkhand, India"),
    "bhubaneswar": (20.2961, 85.8245, "Bhubaneswar, Odisha, India"),
    "kochi": (9.9312, 76.2673, "Kochi, Kerala, India"),
    "thiruvananthapuram": (8.5241, 76.9366, "Thiruvananthapuram, Kerala, India"),
    "trivandrum": (8.5241, 76.9366, "Thiruvananthapuram, Kerala, India"),
    "chandigarh": (30.7333, 76.7794, "Chandigarh, India"),
    "guwahati": (26.1445, 91.7362, "Guwahati, Assam, India"),
}


def _nearest_indian_airport(lat: float, lon: float, exclude_code: Optional[str] = None) -> tuple[str, str, str, float, float, float]:
    best = None
    best_dist = 1e9
    for code, city, label, alat, alon in INDIAN_AIRPORTS:
        if exclude_code and code == exclude_code:
            continue
        dist = _haversine_km(lat, lon, alat, alon)
        if dist < best_dist:
            best_dist = dist
            best = (code, city, label, alat, alon, dist)
    return best  # type: ignore[return-value]


def _pick_corridor_hubs(
    geo: CorridorGeoMetrics, source: str, destination: str, limit: int = 2
) -> list[str]:
    if not geo.source_lat or not geo.dest_lat:
        return []
    direct_km = max(geo.straight_distance_km, 1.0)
    src_l = source.strip().lower()
    dst_l = destination.strip().lower()
    candidates: list[tuple[float, str]] = []
    for hub_name, hlat, hlon in INDIAN_TRANSIT_HUBS:
        if (
            hub_name.lower() in src_l
            or hub_name.lower() in dst_l
            or src_l in hub_name.lower()
            or dst_l in hub_name.lower()
        ):
            continue
        d_src = _haversine_km(geo.source_lat, geo.source_lon, hlat, hlon)
        d_dst = _haversine_km(hlat, hlon, geo.dest_lat, geo.dest_lon)
        if d_src < 15.0 or d_dst < 15.0:
            continue
        detour = (d_src + d_dst) - direct_km
        if detour <= max(85.0, direct_km * 0.5):
            balance_penalty = abs(d_src - d_dst) * 0.25
            candidates.append((detour + balance_penalty, hub_name))
    candidates.sort(key=lambda item: item[0])
    return [name for _, name in candidates[:limit]]


def _pick_corridor_hub(geo: CorridorGeoMetrics, source: str, destination: str) -> Optional[str]:
    hubs = _pick_corridor_hubs(geo, source, destination, limit=1)
    return hubs[0] if hubs else None


def _http_get_text(url: str, timeout: float = 6.5, ua: str = USER_AGENT) -> Optional[str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/json",
            "Accept-Language": "en-IN,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "ignore")
    except Exception:
        return None


def _http_get_json(url: str, timeout: float = 4.0) -> Optional[dict | list]:
    raw = _http_get_text(url, timeout=timeout, ua=OPEN_API_UA)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _http_post_json(
    url: str, payload: dict, headers: Optional[dict[str, str]] = None, timeout: float = 4.5
) -> Optional[dict]:
    hdrs = {
        "User-Agent": OPEN_API_UA,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=hdrs, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _geocode_indian_city(city: str, suffix: str = "India") -> Optional[tuple[float, float, str]]:
    global _LAST_NOMINATIM_TS
    clean_city = re.sub(
        r"\b(jn|junction|central|main|terminus|cantt|town|halt|station|rs)\b",
        "",
        city,
        flags=re.I,
    )
    clean_city = " ".join(clean_city.split()).strip()
    if suffix.lower() == "india":
        alias_hit = INDIAN_CITY_ALIASES.get(clean_city.lower()) or INDIAN_CITY_ALIASES.get(city.strip().lower())
        if alias_hit:
            return alias_hit

    key = f"{(clean_city or city).strip().lower()}::{suffix.lower()}"
    if key in _GEO_CACHE:
        return _GEO_CACHE[key]

    query_str = f"{clean_city or city.strip()}, {suffix}"
    encoded = urllib.parse.quote(query_str)

    # 1. Try Photon OSM geocoder first (fast, no 1 req/sec concurrent throttling)
    photon_url = f"https://photon.komoot.io/api/?q={encoded}&limit=4"
    p_data = _http_get_json(photon_url, timeout=4.5)
    if isinstance(p_data, dict):
        for feat in p_data.get("features") or []:
            try:
                coords = (feat.get("geometry") or {}).get("coordinates") or []
                props = feat.get("properties") or {}
                if len(coords) >= 2:
                    lon, lat = float(coords[0]), float(coords[1])
                    cc = str(props.get("countrycode") or "").upper()
                    in_india_bbox = (6.0 <= lat <= 37.5) and (68.0 <= lon <= 97.5)
                    if cc == "IN" or (not cc and in_india_bbox):
                        label = ", ".join(
                            str(p) for p in (props.get("name"), props.get("state"), props.get("country")) if p
                        ) or (clean_city or city)
                        _GEO_CACHE[key] = (lat, lon, label)
                        return _GEO_CACHE[key]
            except Exception:
                continue

    # 2. Fall back to Nominatim serialized via lock to respect 1 req/s & avoid HTTP 429
    nom_url = f"https://nominatim.openstreetmap.org/search?q={encoded}&countrycodes=in&format=json&limit=1"
    with _NOMINATIM_LOCK:
        elapsed = time.time() - _LAST_NOMINATIM_TS
        if elapsed < 1.05:
            time.sleep(1.05 - elapsed)
        data = _http_get_json(nom_url, timeout=5.5)
        _LAST_NOMINATIM_TS = time.time()

    if isinstance(data, list) and data:
        try:
            lat = float(data[0]["lat"])
            lon = float(data[0]["lon"])
            name = str(data[0].get("display_name") or city)
            _GEO_CACHE[key] = (lat, lon, name)
            return _GEO_CACHE[key]
        except Exception:
            return None
    return None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def fetch_corridor_geo_metrics(source: str, destination: str) -> Optional[CorridorGeoMetrics]:
    """Fetch Indian city coordinates via OpenStreetMap Nominatim and road distance/duration via OSRM."""
    settings = get_settings()
    if not settings.ENABLE_WEB_SEARCH:
        return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_src = pool.submit(_geocode_indian_city, source)
        f_dst = pool.submit(_geocode_indian_city, destination)
        src_geo = f_src.result()
        dst_geo = f_dst.result()

    if not src_geo or not dst_geo:
        return None

    lat1, lon1, src_name = src_geo
    lat2, lon2, dst_name = dst_geo
    straight_km = _haversine_km(lat1, lon1, lat2, lon2)

    osrm_url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{lon1},{lat1};{lon2},{lat2}?overview=false"
    )
    osrm_data = _http_get_json(osrm_url, timeout=4.0)
    road_km = round(straight_km * 1.22, 1)
    driving_min = max(45, int(round((road_km / 55.0) * 60)))
    source_label = "OpenStreetMap India (Live Geo Distance)"

    if isinstance(osrm_data, dict) and osrm_data.get("code") == "Ok":
        routes = osrm_data.get("routes") or []
        if routes:
            road_km = round(float(routes[0]["distance"]) / 1000.0, 1)
            driving_min = max(30, int(round(float(routes[0]["duration"]) / 60.0)))
            source_label = "OpenStreetMap + OSRM India (Live Road Distance & Duration)"

    return CorridorGeoMetrics(
        source_name=src_name,
        destination_name=dst_name,
        straight_distance_km=straight_km,
        road_distance_km=road_km,
        driving_duration_minutes=driving_min,
        data_source=source_label,
        source_lat=lat1,
        source_lon=lon1,
        dest_lat=lat2,
        dest_lon=lon2,
    )


def extract_fare_inr(text: str) -> float:
    m = INR_FARE_PATTERN.search(text or "")
    if not m:
        return 0.0
    try:
        return round(float(m.group(1).replace(",", "")), 2)
    except ValueError:
        return 0.0


def extract_duration_minutes(text: str) -> int:
    if not text:
        return 0
    m = DURATION_PATTERN.search(text)
    if m:
        hrs = int(m.group(1))
        mins = int(m.group(2)) if m.group(2) else 0
        total = hrs * 60 + mins
        if 15 <= total <= 2880:
            return total
    m2 = MINS_ONLY_PATTERN.search(text)
    if m2:
        mins = int(m2.group(1))
        if 15 <= mins <= 2880:
            return mins
    return 0


def _is_blocked_domain(url: str) -> bool:
    lower = url.lower()
    return any(dom in lower for dom in FOREIGN_BLOCKED_DOMAINS)


def _slugify_city(city: str) -> str:
    cleaned = re.sub(r"\b(jn|junction|central|main|terminus|cantt)\b", "", city, flags=re.I)
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", cleaned.strip().lower()).strip("-")
    return cleaned or "station"


def _indian_booking_links(mode: str, source: str, destination: str) -> list[dict[str, str]]:
    s_slug = _slugify_city(source)
    d_slug = _slugify_city(destination)
    if mode == "Train":
        return [
            {
                "provider": "IRCTC",
                "mode": "Train",
                "url": "https://www.irctc.co.in/nget/train-search",
            },
            {
                "provider": "ConfirmTkt",
                "mode": "Train",
                "url": f"https://www.confirmtkt.com/rbooking-d/trains-between-{s_slug}-and-{d_slug}",
            },
        ]
    if mode == "Bus":
        return [
            {
                "provider": "redBus",
                "mode": "Bus",
                "url": f"https://www.redbus.in/bus-tickets/{s_slug}-to-{d_slug}",
            },
            {
                "provider": "AbhiBus",
                "mode": "Bus",
                "url": "https://www.abhibus.com/",
            },
        ]
    return [
        {
            "provider": "IndiGo",
            "mode": "Flight",
            "url": "https://www.goindigo.in/",
        },
        {
            "provider": "MakeMyTrip Flights",
            "mode": "Flight",
            "url": "https://www.makemytrip.com/flights/",
        },
    ]


def _query_configured_search_api(
    query: str, mode: str, category: str, source: str, destination: str
) -> list[dict]:
    settings = get_settings()
    results: list[dict] = []
    booking_links = _indian_booking_links(mode, source, destination)

    if settings.TAVILY_API_KEY.strip():
        data = _http_post_json(
            "https://api.tavily.com/search",
            {
                "api_key": settings.TAVILY_API_KEY.strip(),
                "query": query,
                "search_depth": "basic",
                "max_results": 6,
            },
        )
        if data and isinstance(data.get("results"), list):
            for item in data["results"]:
                url = str(item.get("url") or "")
                if not url or _is_blocked_domain(url):
                    continue
                domain = urllib.parse.urlparse(url).netloc.replace("www.", "")
                results.append(
                    {
                        "title": str(item.get("title") or "Web Result"),
                        "provider": f"Live Web ({domain})",
                        "mode": mode,
                        "category": category,
                        "url": booking_links[0]["url"],
                        "booking_links": booking_links + [{"provider": domain, "mode": mode, "url": url}],
                        "snippet": str(item.get("content") or "")[:320],
                        "source_type": "Live Web Search",
                    }
                )
            return results[:5]

    if settings.SERPER_API_KEY.strip():
        data = _http_post_json(
            "https://google.serper.dev/search",
            {"q": query, "gl": "in", "num": 6},
            headers={"X-API-KEY": settings.SERPER_API_KEY.strip()},
        )
        if data and isinstance(data.get("organic"), list):
            for item in data["organic"]:
                url = str(item.get("link") or "")
                if not url or _is_blocked_domain(url):
                    continue
                domain = urllib.parse.urlparse(url).netloc.replace("www.", "")
                results.append(
                    {
                        "title": str(item.get("title") or "Web Result"),
                        "provider": f"Live Web ({domain})",
                        "mode": mode,
                        "category": category,
                        "url": booking_links[0]["url"],
                        "booking_links": booking_links + [{"provider": domain, "mode": mode, "url": url}],
                        "snippet": str(item.get("snippet") or "")[:320],
                        "source_type": "Live Web Search",
                    }
                )
            return results[:5]

    if settings.GOOGLE_CSE_API_KEY.strip() and settings.GOOGLE_CSE_CX.strip():
        q_enc = urllib.parse.quote(query)
        cse_url = (
            f"https://www.googleapis.com/customsearch/v1"
            f"?key={urllib.parse.quote(settings.GOOGLE_CSE_API_KEY.strip())}"
            f"&cx={urllib.parse.quote(settings.GOOGLE_CSE_CX.strip())}&gl=in&q={q_enc}&num=6"
        )
        data = _http_get_json(cse_url, timeout=4.5)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            for item in data["items"]:
                url = str(item.get("link") or "")
                if not url or _is_blocked_domain(url):
                    continue
                domain = urllib.parse.urlparse(url).netloc.replace("www.", "")
                results.append(
                    {
                        "title": str(item.get("title") or "Web Result"),
                        "provider": f"Live Web ({domain})",
                        "mode": mode,
                        "category": category,
                        "url": booking_links[0]["url"],
                        "booking_links": booking_links + [{"provider": domain, "mode": mode, "url": url}],
                        "snippet": str(item.get("snippet") or "")[:320],
                        "source_type": "Live Web Search",
                    }
                )
            return results[:5]

    return results


def _compute_arrival_time(journey_date: str, dep_hhmm: str, dur_minutes: int) -> str:
    try:
        dep_dt = datetime.strptime(f"{journey_date[:10]} {dep_hhmm[:5]}", "%Y-%m-%d %H:%M")
        arr_dt = dep_dt + timedelta(minutes=dur_minutes)
        return arr_dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "Check on IRCTC / ConfirmTkt"


def fetch_indian_corridor_train_list(source: str, destination: str) -> tuple[list[dict], int, str]:
    """Fetch and briefly cache RailYatri Indian train_list for a source->destination corridor."""
    s_slug = _slugify_city(source)
    d_slug = _slugify_city(destination)
    cache_key = (s_slug, d_slug)
    now = time.time()
    cached = _CORRIDOR_TRAIN_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CORRIDOR_CACHE_TTL_SEC:
        return cached[1], cached[2], cached[3]

    candidate_urls = [
        f"https://www.railyatri.in/{s_slug}-to-{d_slug}-trains",
        f"https://www.railyatri.in/{s_slug}-to-{d_slug}-jn-trains",
    ]
    seo: dict = {}
    matched_url = candidate_urls[0]

    for url in candidate_urls:
        html_body = _http_get_text(url, timeout=7.0)
        if not html_body or "captcha" in html_body.lower() or "cloudflare" in html_body.lower():
            continue
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html_body, re.S)
        if not m:
            continue
        try:
            data = json.loads(m.group(1))
            found_seo = data.get("props", {}).get("pageProps", {}).get("seoData") or {}
            if found_seo.get("train_list"):
                seo = found_seo
                matched_url = url
                break
        except Exception:
            continue

    train_list = seo.get("train_list") or []
    distance_km = int(seo.get("distance") or 0)
    _CORRIDOR_TRAIN_CACHE[cache_key] = (now, train_list, distance_km, matched_url)
    return train_list, distance_km, matched_url


def match_indian_corridor_train(
    source: str,
    destination: str,
    train_number: str,
    train_name: Optional[str] = None,
) -> dict:
    """Evaluate both train_number and train_name against live RailYatri corridor data."""
    train_list, distance_km, matched_url = fetch_indian_corridor_train_list(source, destination)
    num_clean = (train_number or "").strip().lower()
    name_clean = (train_name or "").strip()

    num_match: Optional[dict] = None
    name_match: Optional[dict] = None
    for item in train_list:
        t_num = str(item.get("train_number") or "").strip()
        t_name = str(item.get("train_name") or "").strip()
        if num_clean and t_num.lower() == num_clean and num_match is None:
            num_match = item
        if name_clean and train_names_match(t_name, name_clean) and name_match is None:
            name_match = item

    return {
        "num_match": num_match,
        "name_match": name_match,
        "distance_km": distance_km,
        "source_url": matched_url,
    }


def _query_indian_trains_live(
    source: str,
    destination: str,
    journey_date: str,
    excluded_train_number: Optional[str] = None,
    excluded_train_name: Optional[str] = None,
    geo: Optional[CorridorGeoMetrics] = None,
) -> list[dict]:
    """Fetch real Indian train numbers, names, departures & durations and attach IRCTC/ConfirmTkt booking links."""
    train_list, distance_km, matched_url = fetch_indian_corridor_train_list(source, destination)
    excluded_num = (excluded_train_number or "").strip().lower()
    excluded_name = (excluded_train_name or "").strip()
    booking_links = _indian_booking_links("Train", source, destination)

    results: list[dict] = []
    for item in train_list:
        t_num = str(item.get("train_number") or "").strip()
        t_name = str(item.get("train_name") or "").strip()
        if not t_num or not t_name:
            continue
        if excluded_num and t_num.lower() == excluded_num:
            continue
        if excluded_name and train_names_match(t_name, excluded_name):
            continue

        dep_hhmm = str(item.get("departure_time") or "").strip()
        dur_text = str(item.get("duration") or "").strip()
        dur_mins = extract_duration_minutes(dur_text)
        dep_full = f"{journey_date} {dep_hhmm}" if dep_hhmm else f"{journey_date} (Check IRCTC)"
        arr_full = (
            _compute_arrival_time(journey_date, dep_hhmm, dur_mins)
            if dep_hhmm and dur_mins > 0
            else "Check on IRCTC / ConfirmTkt"
        )
        status_note = str(item.get("status") or "Check live running status")
        dist_note = f"Distance: {distance_km} km. " if distance_km else ""

        results.append(
            {
                "title": f"{t_num} - {t_name}",
                "service_number": t_num,
                "provider": "IRCTC / ConfirmTkt (Live Indian Rail Web)",
                "mode": "Train",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": dep_full,
                "arrival_datetime": arr_full,
                "duration_minutes": dur_mins,
                "snippet": (
                    f"Indian Railways {t_num} {t_name}: Departs {source} at {dep_hhmm}, "
                    f"Duration {dur_text or 'N/A'}. {dist_note}Schedule status: {status_note}. "
                    f"Source page: {matched_url}"
                ),
                "source_type": "Live Web Search",
            }
        )
        if len(results) >= 8:
            break

    # If RailYatri lacks a direct static list for smaller stations (e.g. Jammikunta -> Vijayawada),
    # still surface an honest IRCTC / ConfirmTkt corridor search option (never invent fake train times).
    if not results:
        est_rail_mins = max(45, int(round(geo.driving_duration_minutes * 0.85))) if geo else 0
        dist_info = (
            f"Live Indian corridor (~{geo.road_distance_km} km road / ~{geo.straight_distance_km} km direct). "
            if geo
            else ""
        )
        results.append(
            {
                "title": f"Indian Railways Trains ({source} to {destination})",
                "service_number": "IRCTC / Express",
                "provider": (
                    "IRCTC / ConfirmTkt (Indian Railways Corridor)"
                    if geo
                    else "IRCTC / ConfirmTkt (Official Portal Search)"
                ),
                "mode": "Train",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": f"{journey_date} (Multiple departures)" if geo else f"{journey_date} (Check IRCTC)",
                "arrival_datetime": f"~{est_rail_mins}m" if est_rail_mins > 0 else "Check on IRCTC / ConfirmTkt",
                "duration_minutes": est_rail_mins,
                "snippet": (
                    f"{dist_info}Check Express, Superfast & Passenger trains with live availability on IRCTC or ConfirmTkt."
                ),
                "source_type": "Live Web Search",
            }
        )

    return results


def _query_indian_buses_live(
    source: str,
    destination: str,
    journey_date: str,
    geo: Optional[CorridorGeoMetrics] = None,
) -> list[dict]:
    """Fetch real Indian bus corridor info (IntrCity/RedBus/AbhiBus) with live OSRM road backup."""
    s_slug = _slugify_city(source)
    d_slug = _slugify_city(destination)
    url = f"https://www.railyatri.in/bus-booking/{s_slug}-to-{d_slug}-bus-tickets"
    booking_links = _indian_booking_links("Bus", source, destination)
    html_body = _http_get_text(url, timeout=6.5)

    results: list[dict] = []
    if html_body and "captcha" not in html_body.lower():
        fare = extract_fare_inr(html_body)
        dur_mins = extract_duration_minutes(html_body)
        if dur_mins == 0 and geo:
            dur_mins = max(45, int(round(geo.driving_duration_minutes * 1.08)))
        desc_match = re.search(
            r'<meta[^>]*name=["\']description["\'][^>]*content=["\'](.*?)["\']',
            html_body,
            re.I,
        )
        desc_text = html_lib.unescape(desc_match.group(1)).strip() if desc_match else ""
        fare_note = f"Starting fare mentioned: ₹{fare:.0f}. " if fare > 0 else ""
        dur_note = f"Est. duration ~{dur_mins}m. " if dur_mins > 0 else ""

        results.append(
            {
                "title": f"RedBus / IntrCity / RTC Buses ({source} to {destination})",
                "service_number": "RedBus / RTC",
                "provider": "RedBus / AbhiBus (Live Indian Bus Web)",
                "mode": "Bus",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": "Multiple departure times available",
                "arrival_datetime": "Depends on selected bus",
                "duration_minutes": dur_mins,
                "estimated_fare": fare,
                "snippet": f"{fare_note}{dur_note}{desc_text or 'Check live AC Sleeper, Volvo, and State RTC buses.'}",
                "source_type": "Live Web Search",
            }
        )
    elif geo:
        dur_mins = max(45, int(round(geo.driving_duration_minutes * 1.08)))
        results.append(
            {
                "title": f"RedBus / AbhiBus / State RTC ({source} to {destination})",
                "service_number": "RedBus / RTC",
                "provider": "RedBus / AbhiBus + OpenStreetMap India",
                "mode": "Bus",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": "Multiple departure times available",
                "arrival_datetime": "Depends on selected bus",
                "duration_minutes": dur_mins,
                "estimated_fare": 0.0,
                "snippet": (
                    f"Road corridor distance ~{geo.road_distance_km} km (est. ~{dur_mins}m by road). "
                    "Check live AC Sleeper, Seater, and State RTC timings and fares on RedBus or AbhiBus."
                ),
                "source_type": "Live Web Search",
            }
        )
    else:
        results.append(
            {
                "title": f"RedBus / AbhiBus / State RTC ({source} to {destination})",
                "service_number": "RedBus / RTC",
                "provider": "RedBus / AbhiBus (Official Portal Search)",
                "mode": "Bus",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": "Multiple departure times available",
                "arrival_datetime": "Depends on selected bus",
                "duration_minutes": 0,
                "estimated_fare": 0.0,
                "snippet": (
                    f"Check live AC Sleeper, Seater, and State RTC buses from {source} to {destination} on RedBus or AbhiBus."
                ),
                "source_type": "Live Web Search",
            }
        )

    return results


def _query_indian_flights_live(
    source: str,
    destination: str,
    journey_date: str,
    geo: Optional[CorridorGeoMetrics] = None,
) -> list[dict]:
    """Find Indian airports (direct city airport or nearest Indian hub) and link IndiGo / MakeMyTrip."""
    booking_links = _indian_booking_links("Flight", source, destination)

    if geo and geo.source_lat and geo.dest_lat:
        s_code, s_city, s_label, s_lat, s_lon, s_road = _nearest_indian_airport(
            geo.source_lat, geo.source_lon
        )
        d_code, d_city, d_label, d_lat, d_lon, d_road = _nearest_indian_airport(
            geo.dest_lat, geo.dest_lon, exclude_code=s_code
        )
        air_km = _haversine_km(s_lat, s_lon, d_lat, d_lon)
        est_flight_dur = max(45, int(round(air_km / 10.5 + 35)))
        near_note = (
            f"Nearest airports: {s_city} ({s_code}, ~{s_road:.0f} km from {source}) to "
            f"{d_city} ({d_code}, ~{d_road:.0f} km from {destination}). "
        )
        return [
            {
                "title": f"IndiGo / Air India Flights ({s_city} {s_code} to {d_city} {d_code})",
                "service_number": f"{s_code} -> {d_code}",
                "provider": "IndiGo / MakeMyTrip (Nearest Indian Airport Geo)",
                "mode": "Flight",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": f"{journey_date} (Check flight schedule)",
                "arrival_datetime": f"~{est_flight_dur}m",
                "duration_minutes": est_flight_dur,
                "estimated_fare": 0.0,
                "snippet": (
                    f"{near_note}Flight air distance ~{air_km} km (~{est_flight_dur}m flight time). "
                    "Check live timings and fares on IndiGo or MakeMyTrip."
                ),
                "source_type": "Live Web Search",
            }
        ]

    src_ap = _geocode_indian_city(f"{source} airport", "India")
    dst_ap = _geocode_indian_city(f"{destination} airport", "India")
    if src_ap and dst_ap:
        air_km = _haversine_km(src_ap[0], src_ap[1], dst_ap[0], dst_ap[1])
        est_dur = max(45, int(round(air_km / 10.5 + 35)))
        src_label = src_ap[2].split(",")[0]
        dst_label = dst_ap[2].split(",")[0]

        return [
            {
                "title": f"IndiGo / Air India Flights ({src_label} to {dst_label})",
                "service_number": "Domestic Air",
                "provider": "IndiGo / MakeMyTrip (Live Airport Geo)",
                "mode": "Flight",
                "category": "Direct",
                "url": booking_links[0]["url"],
                "booking_links": booking_links,
                "departure_datetime": f"{journey_date} (Check flight schedule)",
                "arrival_datetime": f"~{est_dur}m",
                "duration_minutes": est_dur,
                "estimated_fare": 0.0,
                "snippet": (
                    f"Direct/connecting Indian domestic flights between {src_label} and {dst_label} "
                    f"(~{air_km} km air distance). Check live timings and fares on IndiGo or MakeMyTrip."
                ),
                "source_type": "Live Web Search",
            }
        ]

    return []


def search_web_for_mode(
    source: str,
    destination: str,
    journey_date: str,
    mode: str,
    geo: Optional[CorridorGeoMetrics] = None,
    excluded_train_number: Optional[str] = None,
    excluded_train_name: Optional[str] = None,
) -> list[dict]:
    """Fetch real Indian live web results using IRCTC/ConfirmTkt/RedBus/IndiGo (never Wikipedia)."""
    settings = get_settings()
    if not settings.ENABLE_WEB_SEARCH:
        return []

    if mode == "Train":
        query = (
            f"site:confirmtkt.com OR site:irctc.co.in OR site:railyatri.in "
            f"trains from {source} to {destination} timetable fare"
        )
        api_hits = _query_configured_search_api(query, "Train", "Direct", source, destination)
        if api_hits:
            return api_hits
        return _query_indian_trains_live(
            source,
            destination,
            journey_date,
            excluded_train_number=excluded_train_number,
            excluded_train_name=excluded_train_name,
            geo=geo,
        )

    if mode == "Bus":
        query = (
            f"site:redbus.in OR site:abhibus.com "
            f"buses from {source} to {destination} timings fare"
        )
        api_hits = _query_configured_search_api(query, "Bus", "Direct", source, destination)
        if api_hits:
            return api_hits
        return _query_indian_buses_live(source, destination, journey_date, geo=geo)

    query = (
        f"site:goindigo.in OR site:airindia.com OR site:makemytrip.com "
        f"flights from {source} to {destination} fare schedule"
    )
    api_hits = _query_configured_search_api(query, "Flight", "Direct", source, destination)
    if api_hits:
        return api_hits
    return _query_indian_flights_live(source, destination, journey_date, geo=geo)


def search_web_connecting_and_multimodal(
    source: str,
    destination: str,
    selected_modes: list[str],
    journey_date: str = "",
    geo: Optional[CorridorGeoMetrics] = None,
) -> list[dict]:
    """Search for connecting/multi-modal Indian routes via configured API or live geo corridor hubs."""
    settings = get_settings()
    if not settings.ENABLE_WEB_SEARCH or not selected_modes:
        return []

    if len(selected_modes) >= 2:
        modes_label = " + ".join(selected_modes)
        query = (
            f"site:confirmtkt.com OR site:redbus.in OR site:makemytrip.com "
            f"{source} to {destination} connecting {' '.join(selected_modes)} India"
        )
        api_hits = _query_configured_search_api(
            query, modes_label, "Multi-Modal", source, destination
        )
        if api_hits:
            return api_hits[:3]

    if not geo:
        return []

    hubs = _pick_corridor_hubs(geo, source, destination, limit=2)
    hub_name = hubs[0] if hubs else "Major Junction Hub"
    alt_hub = hubs[1] if len(hubs) > 1 else None
    mode_set = set(selected_modes)
    results: list[dict] = []

    train_links = _indian_booking_links("Train", source, destination)
    bus_links = _indian_booking_links("Bus", source, destination)
    flight_links = _indian_booking_links("Flight", source, destination)

    road_mins = max(60, int(geo.driving_duration_minutes))
    rail_mins = max(45, int(round(road_mins * 0.85)))

    # B. Connecting Routes (one unique pattern per selected mode)
    if "Train" in mode_set and geo.road_distance_km >= 60:
        for hub_idx, train_hub in enumerate([hub_name] if hub_name else []):
            leg1_m = max(25, round(rail_mins * (0.45 if hub_idx == 0 else 0.52)))
            leg2_m = max(25, rail_mins - leg1_m)
            total_m = leg1_m + 30 + leg2_m
            results.append(
                {
                    "title": f"Connecting Trains via {train_hub} ({source} → {train_hub} → {destination})",
                    "service_number": "Train + Train",
                    "provider": "IRCTC / ConfirmTkt (Corridor Hub Connection)",
                    "mode": "Train",
                    "category": "Connecting",
                    "url": train_links[0]["url"],
                    "booking_links": train_links,
                    "departure_datetime": f"{journey_date} (Connecting schedule)",
                    "arrival_datetime": f"~{total_m}m",
                    "duration_minutes": total_m,
                    "estimated_fare": 0.0,
                    "transfer_details": f"1 Train transfer at {train_hub} (~30m layover)",
                    "snippet": (
                        f"Break journey at {train_hub} when direct seats are full: "
                        f"Train {source} → {train_hub} (~{leg1_m}m) + Train {train_hub} → {destination} (~{leg2_m}m)."
                    ),
                    "segments": [
                        {
                            "mode": "Train",
                            "service_number": "Leg 1",
                            "service_name": f"Train ({source} to {train_hub})",
                            "departure_location": source,
                            "destination_location": train_hub,
                            "departure_datetime": f"{journey_date} (See IRCTC)",
                            "arrival_datetime": f"~{leg1_m}m",
                            "duration_minutes": leg1_m,
                            "estimated_fare": 0.0,
                            "intermediate_stops": train_hub,
                            "service_status": "Verify on IRCTC",
                            "booking_url": train_links[0]["url"],
                        },
                        {
                            "mode": "Train",
                            "service_number": "Leg 2",
                            "service_name": f"Train ({train_hub} to {destination})",
                            "departure_location": train_hub,
                            "destination_location": destination,
                            "departure_datetime": f"{journey_date} (+30m transfer)",
                            "arrival_datetime": f"~{leg2_m}m",
                            "duration_minutes": leg2_m,
                            "estimated_fare": 0.0,
                            "intermediate_stops": destination,
                            "service_status": "Verify on IRCTC",
                            "booking_url": train_links[1]["url"],
                        },
                    ],
                    "source_type": "Live Web Search",
                }
            )

    if "Bus" in mode_set and geo.road_distance_km >= 60:
        leg1_m = max(25, round(road_mins * 0.48))
        leg2_m = max(25, road_mins - leg1_m)
        total_m = leg1_m + 25 + leg2_m
        results.append(
            {
                "title": f"Connecting Buses via {hub_name} ({source} → {hub_name} → {destination})",
                "service_number": "Bus + Bus",
                "provider": "RedBus / AbhiBus (Corridor Bus Hub)",
                "mode": "Bus",
                "category": "Connecting",
                "url": bus_links[0]["url"],
                "booking_links": bus_links,
                "departure_datetime": f"{journey_date} (Connecting buses)",
                "arrival_datetime": f"~{total_m}m",
                "duration_minutes": total_m,
                "estimated_fare": 0.0,
                "transfer_details": f"1 Bus transfer at {hub_name} (~25m wait)",
                "snippet": (
                    f"State RTC / Private bus connection via {hub_name}: "
                    f"{source} → {hub_name} (~{leg1_m}m) + {hub_name} → {destination} (~{leg2_m}m)."
                ),
                "source_type": "Live Web Search",
            }
        )

    s_ap = d_ap = None
    if "Flight" in mode_set and geo.source_lat and geo.dest_lat:
        s_ap = _nearest_indian_airport(geo.source_lat, geo.source_lon)
        d_ap = _nearest_indian_airport(geo.dest_lat, geo.dest_lon, exclude_code=s_ap[0])
        s_code, s_city, _, s_lat, s_lon, s_road = s_ap
        d_code, d_city, _, d_lat, d_lon, d_road = d_ap
        # 1-stop connecting flight via an Indian aviation hub (HYD / BLR / MAA / BOM / DEL)
        aviation_hubs = ("HYD", "BLR", "MAA", "BOM", "DEL")
        best_air_hub = next(
            (
                ap
                for ap in INDIAN_AIRPORTS
                if ap[0] in aviation_hubs and ap[0] not in (s_code, d_code)
            ),
            None,
        )
        if best_air_hub:
            h_code, h_city, _, h_lat, h_lon = best_air_hub
            air_leg1_km = _haversine_km(s_lat, s_lon, h_lat, h_lon)
            air_leg2_km = _haversine_km(h_lat, h_lon, d_lat, d_lon)
            leg1_f = max(40, int(round(air_leg1_km / 10.5 + 30)))
            leg2_f = max(40, int(round(air_leg2_km / 10.5 + 30)))
            total_f = leg1_f + 75 + leg2_f
            results.append(
                {
                    "title": f"Connecting Flights via {h_city} {h_code} ({s_code} → {h_code} → {d_code})",
                    "service_number": f"{s_code}->{h_code}->{d_code}",
                    "provider": "IndiGo / Air India / MakeMyTrip (1-Stop Connecting Air)",
                    "mode": "Flight",
                    "category": "Connecting",
                    "url": flight_links[0]["url"],
                    "booking_links": flight_links,
                    "departure_datetime": f"{journey_date} (1-stop via {h_code})",
                    "arrival_datetime": f"~{total_f}m",
                    "duration_minutes": total_f,
                    "estimated_fare": 0.0,
                    "transfer_details": f"1 Flight layover at {h_city} ({h_code}, ~75m)",
                    "snippet": (
                        f"1-stop connecting Indian domestic flight: {s_code} → {h_code} (~{leg1_f}m) "
                        f"+ {h_code} → {d_code} (~{leg2_f}m) when nonstop seats are unavailable."
                    ),
                    "source_type": "Live Web Search",
                }
            )

    # C. Multi-Modal Routes strictly from user's checked modes
    if {"Train", "Bus"}.issubset(mode_set):
        leg1_m = max(25, round(rail_mins * 0.48))
        leg2_m = max(25, round(road_mins * 0.55))
        total_m = leg1_m + 30 + leg2_m
        results.append(
            {
                "title": f"Train + Bus via {hub_name} ({source} → {hub_name} → {destination})",
                "service_number": "Train + Bus",
                "provider": "IRCTC + RedBus (Multi-Modal Corridor)",
                "mode": "Train + Bus",
                "category": "Multi-Modal",
                "url": train_links[0]["url"],
                "booking_links": [train_links[0], bus_links[0]],
                "departure_datetime": f"{journey_date} (Flexible departures)",
                "arrival_datetime": f"~{total_m}m",
                "duration_minutes": total_m,
                "estimated_fare": 0.0,
                "transfer_details": f"Train to {hub_name}, transfer to Bus (~30m wait)",
                "snippet": (
                    f"Take Indian Railways from {source} to {hub_name} (~{leg1_m}m), then connect "
                    f"via RedBus/RTC bus from {hub_name} to {destination} (~{leg2_m}m)."
                ),
                "segments": [
                    {
                        "mode": "Train",
                        "service_number": "Leg 1",
                        "service_name": f"Train ({source} to {hub_name})",
                        "departure_location": source,
                        "destination_location": hub_name,
                        "departure_datetime": f"{journey_date} (Check IRCTC)",
                        "arrival_datetime": f"~{leg1_m}m",
                        "duration_minutes": leg1_m,
                        "estimated_fare": 0.0,
                        "intermediate_stops": hub_name,
                        "service_status": "Verify on IRCTC",
                        "booking_url": train_links[0]["url"],
                    },
                    {
                        "mode": "Bus",
                        "service_number": "Leg 2",
                        "service_name": f"Bus ({hub_name} to {destination})",
                        "departure_location": hub_name,
                        "destination_location": destination,
                        "departure_datetime": f"{journey_date} (+30m transfer)",
                        "arrival_datetime": f"~{leg2_m}m",
                        "duration_minutes": leg2_m,
                        "estimated_fare": 0.0,
                        "intermediate_stops": destination,
                        "service_status": "Verify on RedBus",
                        "booking_url": bus_links[0]["url"],
                    },
                ],
                "source_type": "Live Web Search",
            }
        )

        # Reverse Multi-Modal: Bus first leg -> Express Train second leg
        bus_hub = alt_hub or hub_name
        b1_m = max(25, round(road_mins * 0.45))
        t2_m = max(25, round(rail_mins * 0.55))
        total_bt = b1_m + 30 + t2_m
        results.append(
            {
                "title": f"Bus + Train via {bus_hub} ({source} → {bus_hub} → {destination})",
                "service_number": "Bus + Train",
                "provider": "RedBus + IRCTC / ConfirmTkt (Multi-Modal Corridor)",
                "mode": "Bus + Train",
                "category": "Multi-Modal",
                "url": bus_links[0]["url"],
                "booking_links": [bus_links[0], train_links[0]],
                "departure_datetime": f"{journey_date} (Bus + Train)",
                "arrival_datetime": f"~{total_bt}m",
                "duration_minutes": total_bt,
                "estimated_fare": 0.0,
                "transfer_details": f"Bus to {bus_hub}, transfer to Train (~30m wait)",
                "snippet": (
                    f"Catch an early bus from {source} to junction {bus_hub} (~{b1_m}m), then board "
                    f"a connecting express train to {destination} (~{t2_m}m)."
                ),
                "segments": [
                    {
                        "mode": "Bus",
                        "service_number": "Leg 1",
                        "service_name": f"Bus ({source} to {bus_hub})",
                        "departure_location": source,
                        "destination_location": bus_hub,
                        "departure_datetime": f"{journey_date} (Check RedBus)",
                        "arrival_datetime": f"~{b1_m}m",
                        "duration_minutes": b1_m,
                        "estimated_fare": 0.0,
                        "intermediate_stops": bus_hub,
                        "service_status": "Verify on RedBus",
                        "booking_url": bus_links[0]["url"],
                    },
                    {
                        "mode": "Train",
                        "service_number": "Leg 2",
                        "service_name": f"Train ({bus_hub} to {destination})",
                        "departure_location": bus_hub,
                        "destination_location": destination,
                        "departure_datetime": f"{journey_date} (+30m transfer)",
                        "arrival_datetime": f"~{t2_m}m",
                        "duration_minutes": t2_m,
                        "estimated_fare": 0.0,
                        "intermediate_stops": destination,
                        "service_status": "Verify on IRCTC",
                        "booking_url": train_links[0]["url"],
                    },
                ],
                "source_type": "Live Web Search",
            }
        )

    if s_ap and d_ap and ({"Train", "Bus"} & mode_set):
        s_code, s_city, _, s_lat, s_lon, s_road = s_ap
        d_code, d_city, _, d_lat, d_lon, d_road = d_ap
        air_km = _haversine_km(s_lat, s_lon, d_lat, d_lon)
        flight_m = max(45, int(round(air_km / 10.5 + 35)))
        src_surface_m = max(25, int(round((max(s_road, 15.0) / 52.0) * 60)))
        dst_surface_m = max(20, int(round((max(d_road, 12.0) / 52.0) * 60)))

        if {"Train", "Flight"}.issubset(mode_set):
            total_tf = src_surface_m + 60 + flight_m
            results.append(
                {
                    "title": f"Train + Flight via {s_city} ({s_code} to {d_code})",
                    "service_number": f"Train + {s_code}->{d_code}",
                    "provider": "IRCTC + IndiGo / MakeMyTrip (Multi-Modal Air)",
                    "mode": "Train + Flight",
                    "category": "Multi-Modal",
                    "url": flight_links[0]["url"],
                    "booking_links": [train_links[0], flight_links[0]],
                    "departure_datetime": f"{journey_date} (Train + Flight)",
                    "arrival_datetime": f"~{total_tf}m",
                    "duration_minutes": total_tf,
                    "estimated_fare": 0.0,
                    "transfer_details": f"Train to {s_city}, Flight {s_code} → {d_code}",
                    "snippet": (
                        f"Travel by train from {source} towards {s_city} (~{src_surface_m}m), then fly "
                        f"{s_code} → {d_code} (~{flight_m}m flight, ~{d_road:.0f} km from {destination})."
                    ),
                    "source_type": "Live Web Search",
                }
            )
            total_ft = flight_m + 45 + dst_surface_m
            results.append(
                {
                    "title": f"Flight + Train via {d_city} ({s_code} → {d_code} + Rail)",
                    "service_number": f"{s_code}->{d_code} + Train",
                    "provider": "IndiGo + IRCTC / ConfirmTkt (Multi-Modal Air)",
                    "mode": "Flight + Train",
                    "category": "Multi-Modal",
                    "url": flight_links[0]["url"],
                    "booking_links": [flight_links[0], train_links[0]],
                    "departure_datetime": f"{journey_date} (Flight + Train)",
                    "arrival_datetime": f"~{total_ft}m",
                    "duration_minutes": total_ft,
                    "estimated_fare": 0.0,
                    "transfer_details": f"Flight {s_code} → {d_code}, Rail from {d_city} to {destination}",
                    "snippet": (
                        f"Fly {s_code} → {d_code} (~{flight_m}m), then connect by express train from "
                        f"{d_city} to {destination} (~{dst_surface_m}m)."
                    ),
                    "source_type": "Live Web Search",
                }
            )

        if {"Bus", "Flight"}.issubset(mode_set):
            total_bf = src_surface_m + 60 + flight_m
            results.append(
                {
                    "title": f"Bus + Flight via {s_city} ({s_code} to {d_code})",
                    "service_number": f"Bus + {s_code}->{d_code}",
                    "provider": "RedBus + IndiGo / MakeMyTrip (Multi-Modal Air)",
                    "mode": "Bus + Flight",
                    "category": "Multi-Modal",
                    "url": flight_links[0]["url"],
                    "booking_links": [bus_links[0], flight_links[0]],
                    "departure_datetime": f"{journey_date} (Bus + Flight)",
                    "arrival_datetime": f"~{total_bf}m",
                    "duration_minutes": total_bf,
                    "estimated_fare": 0.0,
                    "transfer_details": f"Bus to {s_city}, Flight {s_code} → {d_code}",
                    "snippet": (
                        f"Take an airport bus/coach from {source} to {s_city} (~{src_surface_m}m), then fly "
                        f"{s_code} → {d_code} (~{flight_m}m flight, ~{d_road:.0f} km from {destination})."
                    ),
                    "source_type": "Live Web Search",
                }
            )
            total_fb = flight_m + 45 + dst_surface_m
            results.append(
                {
                    "title": f"Flight + Bus via {d_city} ({s_code} → {d_code} + Bus)",
                    "service_number": f"{s_code}->{d_code} + Bus",
                    "provider": "IndiGo + RedBus / AbhiBus (Multi-Modal Air)",
                    "mode": "Flight + Bus",
                    "category": "Multi-Modal",
                    "url": flight_links[0]["url"],
                    "booking_links": [flight_links[0], bus_links[0]],
                    "departure_datetime": f"{journey_date} (Flight + Bus)",
                    "arrival_datetime": f"~{total_fb}m",
                    "duration_minutes": total_fb,
                    "estimated_fare": 0.0,
                    "transfer_details": f"Flight {s_code} → {d_code}, Bus from {d_city} to {destination}",
                    "snippet": (
                        f"Fly {s_code} → {d_code} (~{flight_m}m), then take an airport shuttle/RTC bus from "
                        f"{d_city} to {destination} (~{dst_surface_m}m)."
                    ),
                    "source_type": "Live Web Search",
                }
            )

        if {"Train", "Bus", "Flight"}.issubset(mode_set):
            total_all = src_surface_m + 60 + flight_m + 35 + dst_surface_m
            results.append(
                {
                    "title": f"Train + Flight + Bus ({source} → {s_code} → {d_code} → {destination})",
                    "service_number": f"Train+{s_code}->{d_code}+Bus",
                    "provider": "IRCTC + IndiGo + RedBus (Full 3-Mode Recovery)",
                    "mode": "Train + Flight + Bus",
                    "category": "Multi-Modal",
                    "url": flight_links[0]["url"],
                    "booking_links": [train_links[0], flight_links[0], bus_links[0]],
                    "departure_datetime": f"{journey_date} (3-mode end-to-end)",
                    "arrival_datetime": f"~{total_all}m",
                    "duration_minutes": total_all,
                    "estimated_fare": 0.0,
                    "transfer_details": f"Rail to {s_city} ({s_code}), Flight to {d_city} ({d_code}), Bus to {destination}",
                    "snippet": (
                        f"End-to-end 3-mode corridor: Train {source} → {s_city} (~{src_surface_m}m) + "
                        f"Flight {s_code} → {d_code} (~{flight_m}m) + Bus {d_city} → {destination} (~{dst_surface_m}m)."
                    ),
                    "source_type": "Live Web Search",
                }
            )

    return results


def run_web_search_for_modes(
    source: str,
    destination: str,
    journey_date: str,
    selected_modes: list[str],
    use_web_search: bool = True,
    excluded_train_number: Optional[str] = None,
    excluded_train_name: Optional[str] = None,
) -> tuple[Optional[CorridorGeoMetrics], list[dict]]:
    """Run live Indian geo routing and per-mode live web searches strictly for selected_modes."""
    if not use_web_search:
        return None, []

    geo = fetch_corridor_geo_metrics(source, destination)
    all_results: list[dict] = []
    if not selected_modes:
        return geo, all_results

    with ThreadPoolExecutor(max_workers=4) as pool:
        mode_futures = [
            pool.submit(
                search_web_for_mode,
                source,
                destination,
                journey_date,
                mode,
                geo,
                excluded_train_number,
                excluded_train_name,
            )
            for mode in selected_modes
        ]
        comb_future = pool.submit(
            search_web_connecting_and_multimodal,
            source,
            destination,
            selected_modes,
            journey_date,
            geo,
        )
        for fut in mode_futures:
            all_results.extend(fut.result())
        all_results.extend(comb_future.result())

    return geo, all_results
