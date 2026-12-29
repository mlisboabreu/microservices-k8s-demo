"""Orders service: validates the product with the catalog service, stores the order in PostgreSQL."""
import os

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.catalog_client import CatalogClient, CatalogUnavailable
from app.models import Order, OrderIn
from app.repo import OrderRepo, PostgresOrderRepo


def create_app(repo: OrderRepo, catalog: CatalogClient) -> FastAPI:
    app = FastAPI(title="orders-service", version="1.0.0")
    app.state.repo = repo
    app.state.catalog = catalog

    def get_repo(request: Request) -> OrderRepo:
        return request.app.state.repo

    def get_catalog(request: Request) -> CatalogClient:
        return request.app.state.catalog

    @app.exception_handler(psycopg.OperationalError)
    async def database_down(request: Request, exc: psycopg.OperationalError):
        return JSONResponse(status_code=503, content={"detail": "database unavailable"})

    @app.get("/health")  # liveness: the process is up (does not depend on other services)
    def health():
        return {"status": "ok"}

    @app.get("/ready")  # readiness: can serve traffic (database reachable)
    def ready(repo: OrderRepo = Depends(get_repo)):
        try:
            repo.ping()
        except Exception:
            raise HTTPException(status_code=503, detail="database not ready")
        return {"status": "ready"}

    @app.post("/orders", response_model=Order, status_code=201)
    def create_order(body: OrderIn, repo: OrderRepo = Depends(get_repo), catalog: CatalogClient = Depends(get_catalog)):
        try:
            product = catalog.get_product(body.product_id)
        except CatalogUnavailable:
            raise HTTPException(status_code=503, detail="catalog service unavailable")
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        # the price comes from the catalog, never from the client
        return repo.add(product["id"], product["name"], product["price_cents"], body.quantity)

    @app.get("/orders", response_model=list[Order])
    def list_orders(repo: OrderRepo = Depends(get_repo)):
        return repo.list()

    @app.get("/orders/{order_id}", response_model=Order)
    def get_order(order_id: int, repo: OrderRepo = Depends(get_repo)):
        order = repo.get(order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        return order

    return app


def create_app_from_env() -> FastAPI:
    repo = PostgresOrderRepo(os.environ["DATABASE_URL"])
    repo.init_schema_in_background()
    return create_app(repo, CatalogClient(os.environ["CATALOG_URL"]))
