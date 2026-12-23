"""Unit tests for the 51-destination atlas, unique photos, and Low/Medium/High tiers."""

from __future__ import annotations

from pathlib import Path

from app.data.destinations import (
    DESTINATIONS,
    filter_destinations,
    find_destination,
    get_facets,
)


def test_all_51_destinations_have_unique_existing_images():
    assert len(DESTINATIONS) == 51
    image_urls = [d["image_url"] for d in DESTINATIONS]
    assert len(set(image_urls)) == 51
    for url in image_urls:
        local_file = Path("app") / url.lstrip("/")
        assert local_file.is_file(), f"Missing image file: {local_file}"


def test_destinations_have_all_transport_and_budget_tiers():
    for dest in DESTINATIONS:
        assert dest["nearest_airport"]
        assert dest["nearest_station"]
        assert dest["nearest_bus"]
        tiers = dest["budget_tiers"]
        assert set(tiers.keys()) == {"low", "medium", "high"}
        assert tiers["low"]["estimated_inr"] <= tiers["medium"]["estimated_inr"]
        assert tiers["medium"]["estimated_inr"] <= tiers["high"]["estimated_inr"]


def test_filter_and_lookup_destinations():
    temples = filter_destinations(category="temples")
    beaches = filter_destinations(category="beaches")
    hills = filter_destinations(category="hills")
    famous = filter_destinations(category="famous")
    assert len(temples) >= 6
    assert len(beaches) >= 8
    assert len(hills) >= 10
    assert len(famous) >= 15

    tirupati = find_destination("Tirupati Balaji")
    assert tirupati is not None
    assert "Sri Padmavathi" in " ".join(tirupati["budget_tiers"]["medium"]["places"])

    facets = get_facets()
    assert "India" in facets["countries"]
    assert "Andhra Pradesh" in facets["states"]
