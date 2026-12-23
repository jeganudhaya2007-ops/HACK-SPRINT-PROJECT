"""Location-based Doctor/Hospital & Pharmacy Discovery Service (OpenStreetMap Nominatim + Overpass + optional Google Places).

Strictly honest:
- NEVER fabricates doctors, hospitals, pharmacies, addresses, ratings, opening hours, or medicine stock.
- Uses environment variable GOOGLE_PLACES_API_KEY only on the backend when configured (never exposed to frontend).
- Falls back to free, legitimate OpenStreetMap Nominatim + Overpass API (no API key required).
- If external APIs are unreachable (e.g., offline), returns an explicit service-unavailable message.
"""
import math
import os
from typing import Any, Optional

import httpx

USER_AGENT = os.environ.get("GENEBRIDGE_USER_AGENT", "GeneBridge-Healthcare-Prototype/3.0 (hackathon-educational)")
GOOGLE_PLACES_API_KEY = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def directions_url(lat: float, lon: float) -> str:
    return f"https://www.openstreetmap.org/directions?to={lat}%2C{lon}"


def google_maps_url(lat: float, lon: float, name: str = "") -> str:
    q = f"{lat},{lon}"
    return f"https://www.google.com/maps/dir/?api=1&destination={q}"


def geocode_query(query: str) -> dict[str, Any]:
    """Geocode city, area, or PIN code using OpenStreetMap Nominatim."""
    q = (query or "").strip()
    if len(q) < 2:
        raise ValueError("Please enter a city, area name, or PIN code.")
    try:
        resp = httpx.get(
            NOMINATIM_URL,
            params={"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=10.0,
        )
        resp.raise_for_status()
        items = resp.json()
        if not items:
            return {"found": False, "message": f"No real location found for '{q}'. Try adding city or country name."}
        top = items[0]
        return {
            "found": True,
            "lat": float(top["lat"]),
            "lon": float(top["lon"]),
            "display_name": top.get("display_name", q),
            "source": "OpenStreetMap Nominatim",
        }
    except Exception as exc:
        return {
            "found": False,
            "unavailable": True,
            "message": f"Location geocoding service could not be reached ({type(exc).__name__}). Check your internet connection or use browser GPS.",
        }


def _extract_address(tags: dict[str, Any]) -> str:
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
        tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
        tags.get("addr:postcode"),
    ]
    joined = ", ".join(p for p in parts if p)
    return joined if joined else "Not listed in OpenStreetMap"


def _search_overpass(
    lat: float,
    lon: float,
    radius_m: int,
    kind: str,
    specialty: str = "",
    search_q: str = "",
) -> dict[str, Any]:
    radius_m = max(500, min(int(radius_m), 25000))
    if kind == "pharmacy":
        selector = f'nwr["amenity"="pharmacy"](around:{radius_m},{lat},{lon});'
    else:
        selector = (
            f'nwr["amenity"="hospital"](around:{radius_m},{lat},{lon});'
            f'nwr["amenity"="clinic"](around:{radius_m},{lat},{lon});'
            f'nwr["amenity"="doctors"](around:{radius_m},{lat},{lon});'
        )
    ql = f"[out:json][timeout:15];({selector});out center 50;"

    try:
        resp = httpx.post(
            OVERPASS_URL,
            data={"data": ql},
            headers={"User-Agent": USER_AGENT},
            timeout=18.0,
        )
        resp.raise_for_status()
        elements = resp.json().get("elements", [])
    except Exception as exc:
        return {
            "source": "OpenStreetMap Overpass API",
            "available": False,
            "count": 0,
            "message": f"Live map search API is temporarily unreachable ({type(exc).__name__}). No fabricated listings are shown.",
            "results": [],
        }

    spec_l = (specialty or "").strip().lower()
    q_l = (search_q or "").strip().lower()
    results = []
    seen = set()

    for el in elements:
        tags = el.get("tags") or {}
        name = tags.get("name")
        if not name:
            continue
        c_lat = el.get("lat") if "lat" in el else (el.get("center") or {}).get("lat")
        c_lon = el.get("lon") if "lon" in el else (el.get("center") or {}).get("lon")
        if c_lat is None or c_lon is None:
            continue

        dedup_key = (name.lower().strip(), round(float(c_lat), 4), round(float(c_lon), 4))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        raw_spec = tags.get("healthcare:speciality") or tags.get("healthcare") or tags.get("amenity") or ""
        addr = _extract_address(tags)
        phone = tags.get("phone") or tags.get("contact:phone") or ""
        opening = tags.get("opening_hours") or ""
        website = tags.get("website") or tags.get("contact:website") or ""

        if spec_l and spec_l not in ("all", "") and spec_l not in raw_spec.lower() and spec_l not in name.lower():
            continue
        if q_l and q_l not in name.lower() and q_l not in addr.lower() and q_l not in raw_spec.lower():
            continue

        dist = haversine_km(lat, lon, float(c_lat), float(c_lon))
        item: dict[str, Any] = {
            "id": f"{el.get('type','n')}-{el.get('id')}",
            "name": name,
            "type": tags.get("amenity", kind),
            "specialty": raw_spec.replace(";", ", ").replace("_", " ").title() if raw_spec else "Not specified",
            "address": addr,
            "address_verified": addr != "Not listed in OpenStreetMap",
            "distance_km": dist,
            "lat": float(c_lat),
            "lon": float(c_lon),
            "phone": phone or "Unavailable",
            "opening_hours": opening or "Unavailable",
            "website": website or "",
            "rating": "Unavailable (OpenStreetMap does not provide ratings)",
            "availability": "Unavailable — verify directly with facility",
            "directions_url": directions_url(float(c_lat), float(c_lon)),
            "google_maps_url": google_maps_url(float(c_lat), float(c_lon), name),
            "source": "OpenStreetMap (Overpass API)",
        }
        if kind == "pharmacy":
            item["stock_notice"] = "Medicine stock is NOT verified here. Confirm availability and never substitute medicines without your doctor or pharmacist."
        results.append(item)

    results.sort(key=lambda x: x["distance_km"])
    return {
        "source": "OpenStreetMap Overpass API",
        "available": True,
        "center": {"lat": lat, "lon": lon},
        "radius_m": radius_m,
        "count": len(results),
        "message": (
            f"Found {len(results)} live OpenStreetMap listing(s). Contact/hours shown only when contributed to OSM."
            if results
            else "No matching listings returned by OpenStreetMap in this radius. Try increasing the radius or clearing filters."
        ),
        "results": results[:40],
    }


def _search_google_places(
    lat: float,
    lon: float,
    radius_m: int,
    kind: str,
    specialty: str = "",
    search_q: str = "",
) -> Optional[dict[str, Any]]:
    """Optional backend-only Google Places Nearby Search if GOOGLE_PLACES_API_KEY is set."""
    if not GOOGLE_PLACES_API_KEY:
        return None
    p_type = "pharmacy" if kind == "pharmacy" else "hospital"
    kw = " ".join(x for x in [specialty if specialty != "all" else "", search_q] if x).strip()
    params = {"location": f"{lat},{lon}", "radius": min(int(radius_m), 25000), "type": p_type, "key": GOOGLE_PLACES_API_KEY}
    if kw:
        params["keyword"] = kw
    try:
        resp = httpx.get("https://maps.googleapis.com/maps/api/place/nearbysearch/json", params=params, timeout=12.0)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            return None
        results = []
        for p in data.get("results", []):
            loc = (p.get("geometry") or {}).get("location") or {}
            plat, plon = loc.get("lat"), loc.get("lng")
            if plat is None or plon is None:
                continue
            item: dict[str, Any] = {
                "id": p.get("place_id", ""),
                "name": p.get("name", "Unnamed"),
                "type": kind,
                "specialty": specialty if specialty and specialty != "all" else p_type.title(),
                "address": p.get("vicinity") or "Unavailable",
                "address_verified": bool(p.get("vicinity")),
                "distance_km": haversine_km(lat, lon, float(plat), float(plon)),
                "lat": float(plat),
                "lon": float(plon),
                "phone": "Check Google Maps link",
                "opening_hours": (
                    ("Open now (Google Places)" if (p.get("opening_hours") or {}).get("open_now") else "Closed now (Google Places)")
                    if "open_now" in (p.get("opening_hours") or {})
                    else "Unavailable"
                ),
                "website": "",
                "rating": f"{p['rating']} / 5 ({p.get('user_ratings_total', 0)} reviews)" if "rating" in p else "Unavailable",
                "availability": "Confirm directly with facility",
                "directions_url": directions_url(float(plat), float(plon)),
                "google_maps_url": google_maps_url(float(plat), float(plon), p.get("name", "")),
                "source": "Google Places API",
            }
            if kind == "pharmacy":
                item["stock_notice"] = "Medicine stock is NOT verified here. Confirm with the pharmacy before visiting."
            results.append(item)
        results.sort(key=lambda x: x["distance_km"])
        return {
            "source": "Google Places API",
            "available": True,
            "center": {"lat": lat, "lon": lon},
            "radius_m": radius_m,
            "count": len(results),
            "message": f"Found {len(results)} live Google Places listing(s).",
            "results": results,
        }
    except Exception:
        return None


def find_nearby_places(
    *,
    kind: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    query: str = "",
    radius_m: int = 5000,
    specialty: str = "",
    search_q: str = "",
) -> dict[str, Any]:
    resolved_location = None
    if lat is None or lon is None:
        if not query.strip():
            return {
                "available": False,
                "count": 0,
                "results": [],
                "message": "Provide GPS coordinates or enter a city, area, or PIN code.",
            }
        geo = geocode_query(query)
        if not geo.get("found"):
            return {"available": False, "count": 0, "results": [], "message": geo.get("message", "Location not found.")}
        lat, lon = geo["lat"], geo["lon"]
        resolved_location = geo

    g_res = _search_google_places(lat, lon, radius_m, kind, specialty, search_q)
    if g_res is not None:
        g_res["resolved_location"] = resolved_location
        return g_res

    o_res = _search_overpass(lat, lon, radius_m, kind, specialty, search_q)
    o_res["resolved_location"] = resolved_location
    return o_res
