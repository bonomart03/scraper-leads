"""
filters.py — Business filtering logic and data mapping.
Works with the Playwright scraper dict structure.
"""

from typing import Optional


def has_website(details: dict) -> bool:
    url = details.get("website", "")
    return bool(url and url.strip())


def extract_lead(place_id: str, details: dict) -> Optional[dict]:
    """
    Normalizes a raw business dict into the lead schema.
    Returns None if the business has a website (should not be a lead).
    """
    if has_website(details):
        return None

    return {
        "place_id":      place_id,
        "business_name": details.get("business_name") or "N/A",
        "phone":         details.get("phone"),
        "address":       details.get("address"),
        "category":      details.get("category"),
        "latitude":      details.get("latitude"),
        "longitude":     details.get("longitude"),
        "rating":        details.get("rating"),
        "user_ratings":  details.get("user_ratings"),
    }
