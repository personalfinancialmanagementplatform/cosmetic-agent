"""Admin mutations: authenticate and parse asynchronously, run transactions off-loop."""

from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api.schemas.admin import (
    CostPricingUpdate,
    DailyContentUpdate,
    ProductReviewUpdate,
    UserStatusUpdate,
    read_admin_body,
)
from app.services.product_review_service import ProductImportError
from app.repositories.product_review_files import ReviewStorageError


def create_admin_mutation_router(
    *,
    require_admin,
    postgres_connection,
    update_product_review,
    log_event,
    hash_user_id,
    json_safe,
) -> APIRouter:
    router = APIRouter()
    _hash_user_id = hash_user_id
    _json_safe = json_safe

    def _update_user_status(user_id, payload, account) -> JSONResponse:
        try:
            target_id = UUID(user_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid user id")
        new_status = str(payload.get("status", "")).strip()
        if new_status not in {"active", "suspended"}:
            raise HTTPException(status_code=400, detail="Unsupported user status")
        if str(target_id) == str(account.get("user_id")) and new_status != "active":
            raise HTTPException(
                status_code=400, detail="You cannot suspend your own account"
            )

        with postgres_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE users
                    SET status = %s, updated_at = now()
                    WHERE id = %s AND status <> 'deleted'
                    RETURNING id, status
                    """,
                    (new_status, target_id),
                )
                updated = cursor.fetchone()
                if updated is None:
                    raise HTTPException(status_code=404, detail="User not found")
                if new_status == "suspended":
                    cursor.execute(
                        """
                        UPDATE auth_sessions
                        SET revoked_at = COALESCE(revoked_at, now())
                        WHERE user_id = %s AND revoked_at IS NULL
                        """,
                        (target_id,),
                    )

        log_event(
            event="admin_user_status_updated",
            message="Admin updated user status",
            user_id=account.get("user_id"),
            status="success",
            target_user_hash=_hash_user_id(target_id),
            new_status=new_status,
        )
        return JSONResponse(
            status_code=200,
            headers={"Cache-Control": "no-store"},
            content={"id": str(target_id), "status": new_status},
        )

    def _update_admin_product_review(canonical_key, body, account) -> JSONResponse:
        status = str(body.get("review_status") or "").strip()
        try:
            updated = update_product_review(
                canonical_key,
                review_status=status,
                reviewer_notes=str(body.get("reviewer_notes") or ""),
                duplicate_of=(str(body.get("duplicate_of") or "").strip() or None),
                reviewer_id_hash=_hash_user_id(account.get("user_id")),
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404, detail="Product review candidate not found"
            ) from exc
        except ReviewStorageError as exc:
            raise HTTPException(
                status_code=503, detail="Product review is temporarily unavailable"
            ) from exc
        except ProductImportError as exc:
            log_event(
                event="admin_product_import_failed",
                message="Approved product could not be imported to Neo4j",
                user_id=account.get("user_id"),
                status="error",
                canonical_key=canonical_key,
                import_status=exc.product.get("import_status"),
            )
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        log_event(
            event="admin_product_review_updated",
            message="Admin updated a product review candidate",
            user_id=account.get("user_id"),
            status="success",
            canonical_key=canonical_key,
            review_status=status,
            import_status=updated.get("import_status"),
        )
        return JSONResponse(
            status_code=200,
            headers={"Cache-Control": "no-store"},
            content=updated,
        )

    def _update_admin_daily_content(content_id, body, account) -> JSONResponse:
        try:
            target_id = UUID(content_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid content id") from exc
        allowed_statuses = {
            "pending_review",
            "in_review",
            "published",
            "rejected",
            "archived",
        }
        updates, params = [], []
        for field in ("title", "summary", "reviewer_notes"):
            if field in body:
                value = str(body[field]).strip()
                if field in {"title", "summary"} and not value:
                    raise HTTPException(
                        status_code=400, detail=f"{field} cannot be empty"
                    )
                updates.append(f"{field} = %s")
                params.append(value)
        if "display_priority" in body:
            priority = int(body["display_priority"])
            if priority < 0 or priority > 1000:
                raise HTTPException(
                    status_code=400,
                    detail="display_priority must be between 0 and 1000",
                )
            updates.append("display_priority = %s")
            params.append(priority)
        if "review_status" in body:
            status = str(body["review_status"])
            if status not in allowed_statuses:
                raise HTTPException(status_code=400, detail="Unsupported review status")
            updates.extend(["review_status = %s", "reviewed_at = now()"])
            params.append(status)
            if status == "published":
                updates.extend(
                    ["is_active = TRUE", "published_at = COALESCE(published_at, now())"]
                )
            elif status in {"pending_review", "in_review", "rejected", "archived"}:
                updates.append("is_active = FALSE")
        if not updates:
            raise HTTPException(status_code=400, detail="No supported fields supplied")
        updates.append("updated_at = now()")
        params.append(target_id)
        idempotent_replay = False
        with postgres_connection() as connection:
            with connection.cursor() as cursor:
                # Serialize simultaneous clicks for this row. The second request sees
                # the committed status and becomes a no-op instead of another transition.
                cursor.execute(
                    "SELECT * FROM daily_contents WHERE id = %s FOR UPDATE",
                    (target_id,),
                )
                existing = cursor.fetchone()
                if existing is None:
                    raise HTTPException(
                        status_code=404, detail="Daily content not found"
                    )
                status_only_request = set(body) == {"review_status"}
                same_status = body.get("review_status") == existing.get("review_status")
                if status_only_request and same_status:
                    row = existing
                    idempotent_replay = True
                else:
                    cursor.execute(
                        f"UPDATE daily_contents SET {', '.join(updates)} WHERE id = %s RETURNING *",
                        tuple(params),
                    )
                    row = cursor.fetchone()
            connection.commit()
        if not idempotent_replay:
            log_event(
                event="admin_daily_content_updated",
                message="Admin updated daily content review state",
                user_id=account.get("user_id"),
                status="success",
                content_id=str(target_id),
                review_status=body.get("review_status"),
            )
        return JSONResponse(
            status_code=200,
            headers={
                "Cache-Control": "no-store",
                "X-Idempotent-Replay": "true" if idempotent_replay else "false",
            },
            content=_json_safe(dict(row)),
        )

    def _upsert_cost_pricing(body, admin) -> JSONResponse:
        category = str(body.get("category", "")).strip()
        provider = str(body.get("provider", "")).strip().lower()
        service = str(body.get("service_pattern", "*")).strip() or "*"
        operation = str(body.get("operation_pattern", "*")).strip() or "*"
        if category not in {"ai_model", "memory", "crawler", "other"} or not provider:
            raise HTTPException(status_code=422, detail="Invalid category/provider")
        fields = [
            "input_usd_per_million",
            "cached_input_usd_per_million",
            "output_usd_per_million",
            "usd_per_unit",
        ]
        values = {}
        for field in fields:
            raw = body.get(field)
            if raw in (None, ""):
                values[field] = None
            else:
                try:
                    values[field] = float(raw)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=422, detail=f"Invalid {field}")
                if values[field] < 0:
                    raise HTTPException(status_code=422, detail=f"Invalid {field}")
        if all(values[field] is None for field in fields):
            raise HTTPException(
                status_code=422, detail="At least one price is required"
            )
        with postgres_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO api_usage_pricing
                    (category,provider,service_pattern,operation_pattern,input_usd_per_million,
                     cached_input_usd_per_million,output_usd_per_million,usd_per_unit)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (category,provider,service_pattern,operation_pattern) WHERE active=TRUE
                    DO UPDATE SET input_usd_per_million=EXCLUDED.input_usd_per_million,
                      cached_input_usd_per_million=EXCLUDED.cached_input_usd_per_million,
                      output_usd_per_million=EXCLUDED.output_usd_per_million,
                      usd_per_unit=EXCLUDED.usd_per_unit,updated_at=NOW()
                    RETURNING *""",
                    (
                        category,
                        provider,
                        service,
                        operation,
                        values[fields[0]],
                        values[fields[1]],
                        values[fields[2]],
                        values[fields[3]],
                    ),
                )
                row = dict(cursor.fetchone())
                connection.commit()
        log_event(
            "admin.cost_pricing_updated",
            message="Admin updated API/tool pricing",
            user_id=str(admin.get("user_id", "")),
            provider=provider,
            service=service,
        )
        return JSONResponse(
            content=_json_safe(row), headers={"Cache-Control": "no-store"}
        )

    @router.patch("/users/{user_id}/status")
    async def update_user_status(user_id: str, request: Request) -> JSONResponse:
        account = await run_in_threadpool(require_admin, request)
        payload = await read_admin_body(request, UserStatusUpdate)
        return await run_in_threadpool(_update_user_status, user_id, payload, account)

    @router.patch("/product-reviews/{canonical_key}")
    async def update_admin_product_review(
        canonical_key: str, request: Request
    ) -> JSONResponse:
        account = await run_in_threadpool(require_admin, request)
        payload = await read_admin_body(request, ProductReviewUpdate)
        return await run_in_threadpool(
            _update_admin_product_review, canonical_key, payload, account
        )

    @router.patch("/daily-contents/{content_id}")
    async def update_admin_daily_content(
        content_id: str, request: Request
    ) -> JSONResponse:
        account = await run_in_threadpool(require_admin, request)
        payload = await read_admin_body(request, DailyContentUpdate)
        return await run_in_threadpool(
            _update_admin_daily_content, content_id, payload, account
        )

    @router.post("/costs/pricing")
    async def upsert_cost_pricing(request: Request) -> JSONResponse:
        account = await run_in_threadpool(require_admin, request)
        payload = await read_admin_body(request, CostPricingUpdate)
        return await run_in_threadpool(_upsert_cost_pricing, payload, account)

    return router
