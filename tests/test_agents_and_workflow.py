"""Tests for Pydantic input validation, agents, and LangGraph workflow."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.agents.final_response_agent import final_response_agent
from app.agents.flight_agent import flight_research_agent
from app.agents.hotel_agent import hotel_research_agent
from app.agents.itinerary_agent import itinerary_generation_agent
from app.schemas import TravelRequest
from app.services.nl_parser import parse_natural_language_request
from app.workflow.graph import run_travel_planning_workflow


def test_travel_request_valid(sample_request: TravelRequest):
    assert sample_request.origin == "Hyderabad"
    assert sample_request.destination == "Goa"
    assert sample_request.duration_days == 4
    assert sample_request.nights == 3
    assert sample_request.thread_id is not None


def test_travel_request_rejects_same_origin_and_destination():
    dep = date.today() + timedelta(days=10)
    with pytest.raises(ValidationError):
        TravelRequest(
            origin="Goa",
            destination="goa",
            departure_date=dep,
            return_date=dep + timedelta(days=2),
            travelers=2,
            budget_inr=15000,
        )


def test_travel_request_rejects_invalid_date_order():
    dep = date.today() + timedelta(days=10)
    with pytest.raises(ValidationError):
        TravelRequest(
            origin="Hyderabad",
            destination="Jaipur",
            departure_date=dep,
            return_date=dep - timedelta(days=1),
            travelers=2,
            budget_inr=15000,
        )


def test_travel_request_rejects_low_budget():
    with pytest.raises(ValidationError):
        TravelRequest(
            origin="Hyderabad",
            destination="Goa",
            travelers=2,
            budget_inr=500,
        )


def test_natural_language_parser_extracts_core_fields():
    req = parse_natural_language_request(
        "I want to travel from Hyderabad to Goa for 4 days with a budget of "
        "₹20,000 for 2 people. I prefer beaches, sightseeing and affordable hotels."
    )
    assert req.origin == "Hyderabad"
    assert req.destination == "Goa"
    assert req.duration_days == 4
    assert req.travelers == 2
    assert req.budget_inr == 20000
    assert "beaches" in req.travel_preferences
    assert "sightseeing" in req.travel_preferences
    assert req.accommodation_preference == "affordable"


def test_each_agent_separately_with_mock_adapters(sample_request: TravelRequest):
    base_state = {
        "thread_id": sample_request.thread_id,
        "request": sample_request.model_dump(mode="json"),
        "natural_language_prompt": sample_request.natural_language_prompt or "",
        "budget_tight": False,
        "agent_sources": {},
        "warnings": [],
        "conversation_history": [],
    }

    flight_out = flight_research_agent(base_state)
    assert flight_out["flight_research"]["data_source"] == "mock"
    assert len(flight_out["flight_research"]["flights"]) >= 1
    assert flight_out["flight_research"]["origin_iata"] == "HYD"
    assert flight_out["flight_research"]["destination_iata"] == "GOI"

    state_after_flights = {**base_state, **flight_out}
    hotel_out = hotel_research_agent(state_after_flights)
    assert hotel_out["hotel_research"]["data_source"] == "mock"
    assert len(hotel_out["hotel_research"]["hotels"]) >= 3
    assert hotel_out["hotel_research"]["recommended_stay"] is not None

    state_after_hotels = {**state_after_flights, **hotel_out}
    itin_out = itinerary_generation_agent(state_after_hotels)
    assert itin_out["itinerary"]["data_source"] == "mock"
    assert len(itin_out["itinerary"]["days"]) == 4
    for day in itin_out["itinerary"]["days"]:
        assert [s["time_of_day"] for s in day["activities"]] == [
            "Morning",
            "Afternoon",
            "Evening",
        ]

    state_after_itin = {**state_after_hotels, **itin_out}
    final_out = final_response_agent(state_after_itin)
    breakdown = final_out["final_recommendation"]["budget_breakdown"]
    assert breakdown["total_estimated_inr"] > 0
    assert breakdown["user_budget_inr"] == 20000
    assert breakdown["contingency_inr"] > 0


def test_full_langgraph_workflow_and_thread_continuation(sample_request: TravelRequest):
    plan = run_travel_planning_workflow(sample_request)
    assert plan.thread_id == sample_request.thread_id
    assert plan.overall_data_source == "mock"
    assert plan.duration_days == 4
    assert len(plan.flight_research.flights) >= 1
    assert len(plan.hotel_research.hotels) >= 3
    assert len(plan.itinerary.days) == 4
    assert plan.final_recommendation.budget_breakdown.total_estimated_inr > 0
    assert len(plan.warnings) >= 1

    # Re-run on the same thread with a follow-up refinement
    refined = run_travel_planning_workflow(
        sample_request,
        follow_up_note="Add more relaxed beach cafe time on Day 2",
    )
    assert refined.thread_id == plan.thread_id
    assert "Add more relaxed beach cafe time on Day 2" in refined.itinerary.summary
