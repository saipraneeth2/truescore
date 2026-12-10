"""Product lookup: text search, barcode scan, detail, and better options."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import ColumnElement, and_, or_

from app.api.deps import ConfigDep, SessionDep, require_product
from app.models import Brand, Product
from app.schemas import (
    AlternativeOut,
    AlternativesResponse,
    ProductOut,
    ProductSearchResponse,
    ProductWithScore,
    ScoreSummary,
)
from app.services.alternatives import find_alternatives
from app.services.scoring import current_score, current_scores, load_product_by_barcode, product_query

router = APIRouter(prefix="/products", tags=["products"])


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _matches(word: str) -> ColumnElement[bool]:
    pattern = _like(word)
    return or_(
        Product.name.ilike(pattern, escape="\\"),
        Brand.name.ilike(pattern, escape="\\"),
        Product.subcategory.ilike(pattern, escape="\\"),
        Product.barcode == word,
    )


@router.get("", response_model=ProductSearchResponse, response_model_by_alias=True)
def search_products(
    session: SessionDep,
    config: ConfigDep,
    q: Annotated[str | None, Query(max_length=100, description="Words to match in name, brand or type, or a barcode")] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=60)] = 20,
) -> ProductSearchResponse:
    statement = product_query().join(Product.brand)
    words = (q or "").split()
    if words:
        statement = statement.where(and_(*(_matches(word) for word in words)))
    if category:
        statement = statement.where(Product.category == category)
    products = list(session.scalars(statement.order_by(Product.name).limit(limit)))
    records = current_scores(session, products, config)
    return ProductSearchResponse(
        query=q,
        items=[ProductWithScore.build(product, records[product.id]) for product in products],
    )


@router.get("/barcode/{barcode}", response_model=ProductWithScore, response_model_by_alias=True)
def get_by_barcode(barcode: str, session: SessionDep, config: ConfigDep) -> ProductWithScore:
    product = load_product_by_barcode(session, barcode.strip())
    if product is None:
        raise HTTPException(status_code=404, detail=f"No product with barcode {barcode}.")
    return ProductWithScore.build(product, current_score(session, product, config))


@router.get("/{product_id}", response_model=ProductWithScore, response_model_by_alias=True)
def get_product(product_id: int, session: SessionDep, config: ConfigDep) -> ProductWithScore:
    product = require_product(session, product_id)
    return ProductWithScore.build(product, current_score(session, product, config))


@router.get("/{product_id}/alternatives", response_model=AlternativesResponse, response_model_by_alias=True)
def get_alternatives(
    product_id: int,
    session: SessionDep,
    config: ConfigDep,
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
) -> AlternativesResponse:
    product = require_product(session, product_id)
    current, alternatives = find_alternatives(session, product, config, limit)
    return AlternativesResponse(
        product_id=product.id,
        category=product.category,
        subcategory=product.subcategory,
        current_score=current.true_score,
        alternatives=[
            AlternativeOut(
                product=ProductOut.from_model(item.product),
                score=ScoreSummary.from_record(item.record),
                score_delta=item.delta,
                reason=item.reason,
                reason_key=item.reason_key,
            )
            for item in alternatives
        ],
    )
