import os
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")

app = FastAPI()


class ItemIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    quantity: int = Field(ge=0, le=2147483647)


class ItemUpdate(BaseModel):
    quantity: int = Field(ge=0, le=2147483647)


async def request_catalog(method, path, payload=None, params=None):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.request(
                method,
                CATALOG_URL + path,
                json=payload,
                params=params
            )

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=503,
            detail="Превышено время ожидания ответа каталога"
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Сервис каталога недоступен"
        )

    if response.status_code >= 500:
        raise HTTPException(
            status_code=503,
            detail="Сервис каталога временно недоступен"
        )

    try:
        return response.status_code, response.json()

    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="Получен некорректный ответ от каталога"
        )


async def forward(method, path, payload=None, params=None):
    status_code, data = await request_catalog(
        method,
        path,
        payload,
        params
    )

    return JSONResponse(
        status_code=status_code,
        content=data
    )


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/items")
async def items(min_quantity: int = Query(0, ge=0, le=2147483647)):
    return await forward(
        "GET",
        "/items",
        params={"min_quantity": min_quantity}
    )


@app.post("/api/items", status_code=201)
async def add_item(item: ItemIn):
    return await forward(
        "POST",
        "/items",
        item.model_dump()
    )


@app.patch("/api/items/{id}")
async def update_item(id: int, item: ItemUpdate):
    return await forward(
        "PATCH",
        f"/items/{id}",
        item.model_dump()
    )


@app.get("/api/status")
async def status():
    try:
        code, data = await request_catalog(
            "GET",
            "/healthz"
        )

        available = code == 200 and data == {"status": "ok"}

    except HTTPException:
        available = False

    return JSONResponse(
        status_code=200 if available else 503,
        content={
            "gateway": "ok",
            "catalog": "ok" if available else "unavailable"
        }
    )