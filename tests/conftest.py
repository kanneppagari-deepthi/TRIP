"""Shared pytest fixtures for TripMate AI tests."""

from __future__ import annotations

import os
from datetime import date, timedelta

import pytest

# Force mock mode and prevent accidental live calls during unit/integration tests
os.environ["USE_MOCK_DATA"] = "true"
os.environ["ALLOW_MOCK_FALLBACK"] = "true"
os.environ["APP_ENV"] = "testing"

from app.config import get_settings
from app.schemas import TravelRequest


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def sample_request() -> TravelRequest:
    dep = date.today() + timedelta(days=14)
    ret = dep + timedelta(days=3)
    return TravelRequest(
        origin="Hyderabad",
        destination="Goa",
        departure_date=dep,
        return_date=ret,
        travelers=2,
        budget_inr=20000,
        travel_preferences=["beaches", "sightseeing"],
        accommodation_preference="affordable",
        travel_type="friends",
        natural_language_prompt=(
            "I want to travel from Hyderabad to Goa for 4 days with a budget of "
            "₹20,000 for 2 people. I prefer beaches, sightseeing and affordable hotels."
        ),
    )
