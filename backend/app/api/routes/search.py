"""Keyword / semantic / hybrid invoice search with filters."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_embedder, get_db
from app.search.service import SearchFilters, SearchHit, search

router = APIRouter(tags=["search"])


class SearchResponse(BaseModel):
    mode: str
    query: str
    items: list[SearchHit]


@router.get("/search", response_model=SearchResponse)
async def search_invoices(request: Request, q: str = Query("", max_length=500),
                          mode: Literal["keyword", "semantic", "hybrid"] = "hybrid",
                          supplier: str | None = Query(None, max_length=200),
                          currency: str | None = Query(None, max_length=3),
                          needs_review: bool | None = None, date_from: date | None = None, date_to: date | None = None,
                          min_total: Decimal | None = None, max_total: Decimal | None = None,
                          status: str | None = None, limit: int = Query(20, ge=1, le=100),
                          session: AsyncSession = Depends(get_db)):
    filters = SearchFilters(supplier=supplier, currency=currency, needs_review=needs_review, date_from=date_from,
                            date_to=date_to, min_total=min_total, max_total=max_total, status=status)
    has_filter = any(v is not None for v in vars(filters).values())
    if not q.strip() and not has_filter:
        raise HTTPException(422, "Provide a query (q) or at least one filter.")
    hits = await search(session, q, mode=mode, limit=limit, filters=filters, embedder=get_app_embedder(request))
    return SearchResponse(mode=mode if q.strip() else "filter", query=q, items=hits)
