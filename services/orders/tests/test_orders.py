import httpx
from fastapi.testclient import TestClient

from app.catalog_client import CatalogClient
from app.main import create_app
from app.repo import InMemoryOrderRepo

PRODUCT = {"id": 2, "name": "USB-C hub", "price_cents": 8900}


def catalog_returning(handler):
    return CatalogClient("http://catalog", transport=httpx.MockTransport(handler))


def ok_catalog(request: httpx.Request):
    if request.url.path == "/products/2":
        return httpx.Response(200, json=PRODUCT)
    return httpx.Response(404, json={"detail": "Product not found"})


def make_client(handler=ok_catalog, repo=None):
    return TestClient(create_app(repo or InMemoryOrderRepo(), catalog_returning(handler)))


def test_creates_an_order_using_the_price_from_the_catalog():
    res = make_client().post("/orders", json={"product_id": 2, "quantity": 3})
    assert res.status_code == 201
    body = res.json()
    assert (body["product_name"], body["unit_price_cents"], body["total_cents"]) == ("USB-C hub", 8900, 26700)


def test_a_price_sent_by_the_client_is_ignored():
    res = make_client().post("/orders", json={"product_id": 2, "quantity": 1, "unit_price_cents": 1})
    assert res.json()["unit_price_cents"] == 8900


def test_unknown_product_is_404_and_nothing_is_saved():
    repo = InMemoryOrderRepo()
    res = make_client(repo=repo).post("/orders", json={"product_id": 99, "quantity": 1})
    assert res.status_code == 404
    assert repo.list() == []


def test_catalog_down_gives_503_and_nothing_is_saved():
    def broken(request):
        raise httpx.ConnectError("connection refused")

    repo = InMemoryOrderRepo()
    res = make_client(broken, repo).post("/orders", json={"product_id": 2, "quantity": 1})
    assert res.status_code == 503
    assert repo.list() == []


def test_catalog_error_status_gives_503():
    res = make_client(lambda r: httpx.Response(500)).post("/orders", json={"product_id": 2, "quantity": 1})
    assert res.status_code == 503


def test_validates_quantity():
    client = make_client()
    for qty in (0, -1, 101, "x"):
        assert client.post("/orders", json={"product_id": 2, "quantity": qty}).status_code == 422
    assert client.post("/orders", json={"quantity": 1}).status_code == 422


def test_lists_newest_first_and_gets_by_id():
    client = make_client()
    client.post("/orders", json={"product_id": 2, "quantity": 1})
    client.post("/orders", json={"product_id": 2, "quantity": 2})
    assert [o["quantity"] for o in client.get("/orders").json()] == [2, 1]
    assert client.get("/orders/1").json()["quantity"] == 1
    assert client.get("/orders/42").status_code == 404


def test_health_does_not_depend_on_the_catalog_but_ready_depends_on_the_database():
    class DeadRepo(InMemoryOrderRepo):
        def ping(self):
            raise RuntimeError("db down")

    client = make_client(lambda r: httpx.Response(500), DeadRepo())
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    assert make_client().get("/ready").status_code == 200


def test_database_error_is_a_503_not_a_500():
    import psycopg

    class FlakyRepo(InMemoryOrderRepo):
        def add(self, *args):
            raise psycopg.OperationalError("connection refused")

        def list(self):
            raise psycopg.OperationalError("connection refused")

    client = make_client(repo=FlakyRepo())
    assert client.post("/orders", json={"product_id": 2, "quantity": 1}).status_code == 503
    assert client.get("/orders").status_code == 503
