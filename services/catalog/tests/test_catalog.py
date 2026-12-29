from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_lists_products_with_integer_prices():
    products = client.get("/products").json()
    assert len(products) == 3
    assert all(isinstance(p["price_cents"], int) and p["price_cents"] > 0 for p in products)


def test_gets_one_product():
    assert client.get("/products/2").json()["name"] == "USB-C hub"


def test_unknown_product_is_404():
    assert client.get("/products/999").status_code == 404


def test_non_numeric_id_is_422():
    assert client.get("/products/abc").status_code == 422
