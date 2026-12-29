"""Catalog service: read-only list of products. Stateless, so it can run with several replicas."""
from fastapi import FastAPI, HTTPException

PRODUCTS = {
    1: {"id": 1, "name": "Mechanical keyboard", "price_cents": 24900},
    2: {"id": 2, "name": "USB-C hub", "price_cents": 8900},
    3: {"id": 3, "name": "Laptop stand", "price_cents": 12900},
}

app = FastAPI(title="catalog-service", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/products")
def list_products():
    return list(PRODUCTS.values())


@app.get("/products/{product_id}")
def get_product(product_id: int):
    product = PRODUCTS.get(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
