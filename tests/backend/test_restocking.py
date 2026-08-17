"""
Tests for restocking API endpoints and the demand-forecast fields they rely on.
"""
import re
from datetime import datetime, timedelta

import pytest


VALID_PAYLOAD = {
    "items": [
        {"sku": "WDG-001", "name": "Industrial Widget Type A", "quantity": 100, "unit_price": 12.5},
        {"sku": "CTL-330", "name": "Logic Controller Board", "quantity": 5, "unit_price": 480.0},
    ],
    "budget": 5000,
}


class TestDemandRestockingFields:
    """Demand forecasts must carry the cost/stock data the Restocking tab needs."""

    def test_demand_has_unit_cost_and_current_stock(self, client):
        """Test that every forecast has numeric unit_cost and current_stock."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for forecast in data:
            assert "unit_cost" in forecast
            assert "current_stock" in forecast
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["current_stock"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["current_stock"] >= 0

    def test_demand_has_at_least_one_shortfall(self, client):
        """Test that the demo data gives the Restocking tab something to recommend."""
        data = client.get("/api/demand").json()
        shortfalls = [f for f in data if f["forecasted_demand"] > f["current_stock"]]
        assert len(shortfalls) > 0


class TestRestockingOrdersEndpoints:
    """Test suite for /api/restocking/orders."""

    def test_create_restocking_order(self, client):
        """Test submitting a valid restocking order."""
        response = client.post("/api/restocking/orders", json=VALID_PAYLOAD)
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["customer"] == "Internal Restocking"
        assert re.fullmatch(r"RST-2025-\d{4}", order["order_number"])
        assert order["budget"] == VALID_PAYLOAD["budget"]
        assert len(order["items"]) == 2
        for item in order["items"]:
            assert {"sku", "name", "quantity", "unit_price"} <= set(item)

    def test_restocking_order_total_value_calculation(self, client):
        """Test that total_value equals the sum of quantity * unit_price."""
        order = client.post("/api/restocking/orders", json=VALID_PAYLOAD).json()
        expected = sum(i["quantity"] * i["unit_price"] for i in VALID_PAYLOAD["items"])
        assert abs(order["total_value"] - expected) < 0.01

    def test_restocking_order_lead_time_and_delivery(self, client):
        """Test lead time is positive and expected_delivery = order_date + lead time."""
        order = client.post("/api/restocking/orders", json=VALID_PAYLOAD).json()
        assert isinstance(order["lead_time_days"], int)
        assert order["lead_time_days"] > 0

        order_date = datetime.fromisoformat(order["order_date"])
        expected_delivery = datetime.fromisoformat(order["expected_delivery"])
        assert expected_delivery - order_date == timedelta(days=order["lead_time_days"])

    def test_restocking_order_lead_time_uses_slowest_item(self, client):
        """Test the order lead time is the max of the item lead times (CTL is 28 days)."""
        order = client.post("/api/restocking/orders", json=VALID_PAYLOAD).json()
        assert order["lead_time_days"] == 28

    def test_get_restocking_orders_returns_created(self, client):
        """Test that a submitted order is returned by the list endpoint."""
        created = client.post("/api/restocking/orders", json=VALID_PAYLOAD).json()

        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # In-memory list persists across tests, so assert membership not count.
        assert any(o["order_number"] == created["order_number"] for o in data)

    def test_restocking_orders_not_in_customer_orders(self, client):
        """Test that restocking orders never leak into /api/orders."""
        client.post("/api/restocking/orders", json=VALID_PAYLOAD)
        orders = client.get("/api/orders").json()
        assert not any(o["order_number"].startswith("RST-") for o in orders)

    def test_empty_items_rejected(self, client):
        """Test that an order with no items is a validation error."""
        response = client.post("/api/restocking/orders", json={"items": [], "budget": 1000})
        assert response.status_code == 422

    def test_zero_quantity_rejected(self, client):
        """Test that an item with quantity 0 is a validation error."""
        payload = {"items": [{"sku": "WDG-001", "name": "x", "quantity": 0, "unit_price": 1}], "budget": 10}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 422
