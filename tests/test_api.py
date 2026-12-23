"""End-to-end FastAPI endpoint and web page tests."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


def test_health_and_pages():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        data = health.json()
        assert data["app_name"] == "TripMate AI"
        assert "database_connected" in data
        assert "integrations" in data
        # Ensure no secret keys leak through /health
        serialized = health.text.lower()
        assert "api_key" not in serialized
        assert "password" not in serialized

        for route in ["/", "/planner", "/results", "/about", "/contact"]:
            resp = client.get(route)
            assert resp.status_code == 200, f"Page {route} failed"


def test_plan_trip_api_lifecycle_and_history():
    dep = (date.today() + timedelta(days=14)).isoformat()
    ret = (date.today() + timedelta(days=17)).isoformat()

    with TestClient(app) as client:
        payload = {
            "origin": "Hyderabad",
            "destination": "Goa",
            "departure_date": dep,
            "return_date": ret,
            "travelers": 2,
            "budget_inr": 20000,
            "travel_preferences": ["beaches", "sightseeing"],
            "accommodation_preference": "affordable",
            "travel_type": "friends",
        }
        create_resp = client.post("/api/plan-trip", json=payload)
        assert create_resp.status_code == 201
        plan = create_resp.json()
        thread_id = plan["thread_id"]
        assert plan["overall_data_source"] == "mock"
        assert plan["duration_days"] == 4
        assert plan["final_recommendation"]["budget_breakdown"]["user_budget_inr"] == 20000

        get_resp = client.get(f"/api/trip/{thread_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["thread_id"] == thread_id

        results_page = client.get(f"/results/{thread_id}")
        assert results_page.status_code == 200
        assert "Goa" in results_page.text
        assert "MOCK" in results_page.text

        cont_resp = client.post(
            f"/api/trip/{thread_id}/continue",
            json={"message": "Focus more on sunset spots and local food"},
        )
        assert cont_resp.status_code == 200
        assert "sunset spots" in cont_resp.json()["itinerary"]["summary"]

        hist_resp = client.get("/api/history")
        assert hist_resp.status_code == 200
        assert any(item["thread_id"] == thread_id for item in hist_resp.json())


def test_natural_language_endpoint_and_error_handling():
    with TestClient(app) as client:
        resp = client.post(
            "/api/plan-trip/natural",
            json={
                "prompt": (
                    "I want to travel from Hyderabad to Goa for 4 days with a budget "
                    "of ₹20,000 for 2 people. I prefer beaches, sightseeing and affordable hotels."
                )
            },
        )
        assert resp.status_code == 201
        assert resp.json()["request"]["destination"] == "Goa"

        bad_trip = client.get("/api/trip/non-existent-thread-id")
        assert bad_trip.status_code == 404

        bad_validation = client.post(
            "/api/plan-trip",
            json={"origin": "Goa", "destination": "Goa", "budget_inr": 100},
        )
        assert bad_validation.status_code == 422


def test_contact_endpoint():
    with TestClient(app) as client:
        resp = client.post(
            "/api/contact",
            json={
                "name": "Demo Student",
                "email": "student@example.com",
                "subject": "Project Feedback",
                "message": "Testing the TripMate AI contact endpoint end to end.",
            },
        )
        assert resp.status_code == 201
        assert resp.json()["status"] == "received"
        assert resp.json()["feedback"]["name"] == "Demo Student"

        fb = client.get("/api/feedback")
        assert fb.status_code == 200
        assert any(item["subject"] == "Project Feedback" for item in fb.json())
        assert "student@example.com" not in fb.text


def test_auth_login_surrounding_tiers_and_planner_backdrop():
    with TestClient(app) as client:
        # Admin page and admin API endpoint have been removed
        assert client.get("/admin").status_code == 404
        assert client.get("/api/admin/overview").status_code == 404

        # Dashboard, explore, and centered login pages render cleanly
        assert client.get("/dashboard").status_code == 200
        assert client.get("/explore").status_code == 200
        login_page = client.get("/login")
        assert login_page.status_code == 200
        assert "auth-card-centered" in login_page.text

        # Planner applies safe clicked image backdrop and rejects unsafe paths
        safe_planner = client.get("/planner?dest=Jaipur&bg=/static/images/jaipur.jpg")
        assert safe_planner.status_code == 200
        assert "has-photo-bg" in safe_planner.text
        assert "/static/images/jaipur.jpg" in safe_planner.text

        unsafe_planner = client.get("/planner?bg=https://evil.example/x.jpg")
        assert unsafe_planner.status_code == 200
        assert "evil.example" not in unsafe_planner.text

        # AI Assistant returns Low / Medium / High surrounding places for temples, beaches, hills, etc.
        for level, expected_phrase in [
            ("low", "Low Budget"),
            ("medium", "Medium Budget"),
            ("high", "High Budget"),
        ]:
            ai_resp = client.post(
                "/api/assistant",
                json={
                    "question": "Explore Tirupati Balaji",
                    "place": "Tirupati Balaji",
                    "budget_level": level,
                },
            )
            assert ai_resp.status_code == 200
            body = ai_resp.json()
            assert expected_phrase in body["reply"]
            assert body["place"]["budget_tiers"][level]["places"]

        # User login works and favorites toggle persists
        u_login = client.post(
            "/api/auth/login",
            json={"email": "user@tripmate.ai", "password": "User@123"},
        )
        assert u_login.status_code == 200
        assert u_login.json()["user"]["role"] == "user"

        fav = client.post("/api/favorites/toggle", json={"destination": "Goa"})
        assert fav.status_code == 200
        assert "Goa" in fav.json()["favorites"]

        # New user registration works
        reg = client.post(
            "/api/auth/register",
            json={
                "name": "Fresh Traveler",
                "email": "fresh_traveler_test@example.com",
                "password": "Password123",
                "location": "Bengaluru",
            },
        )
        assert reg.status_code == 201
        assert reg.json()["user"]["role"] == "user"

