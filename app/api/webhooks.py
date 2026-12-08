from __future__ import annotations

import logging
from typing import Any

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.checkout import ensure_activation_token_for_order, store_activation_token
from app.api.deps import get_yookassa
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.security import constant_time_equals
from app.models.entities import OrderStatus
from app.services.payments import process_yookassa_notification

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/yookassa")
async def yookassa_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    payload: dict[str, Any] = await request.json()
    client = get_yookassa()
    status, order = await process_yookassa_notification(
        session, client, event=payload, settings=settings
    )
    if order and order.status == OrderStatus.paid_unactivated:
        raw = await ensure_activation_token_for_order(session, order, settings)
        store_activation_token(order.id, raw)
    await session.commit()
    return {"status": status}


async def _handle_telegram_update(
    request: Request,
    settings: Settings,
    x_telegram_bot_api_secret_token: str | None,
) -> dict[str, bool]:
    if settings.telegram_webhook_secret:
        if not x_telegram_bot_api_secret_token or not constant_time_equals(
            x_telegram_bot_api_secret_token, settings.telegram_webhook_secret
        ):
            raise HTTPException(status_code=403, detail="Bad secret_token")
    update = await request.json()
    bot = request.app.state.bot
    dp = request.app.state.dispatcher
    if bot is None or dp is None:
        raise HTTPException(status_code=503, detail="Bot not configured")
    from aiogram.types import Update

    try:
        await dp.feed_update(bot, Update.model_validate(update))
    except TelegramForbiddenError:
        # User blocked the bot (or chat forbidden). ACK so Telegram drops the update
        # instead of retrying forever with HTTP 500.
        logger.info("telegram update ignored: bot blocked/forbidden")
        return {"ok": True}
    except TelegramBadRequest as exc:
        # Stale chat/message — acknowledge to clear webhook backlog.
        logger.info("telegram update ignored: bad request: %s", exc)
        return {"ok": True}
    return {"ok": True}


@router.post("/telegram")
async def telegram_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    return await _handle_telegram_update(
        request, settings, x_telegram_bot_api_secret_token
    )


# Bothost docs commonly use POST /webhook — keep a root alias.
root_webhook_router = APIRouter(tags=["webhooks"])


@root_webhook_router.post("/webhook")
async def telegram_webhook_bothost_alias(
    request: Request,
    settings: Settings = Depends(get_settings),
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    return await _handle_telegram_update(
        request, settings, x_telegram_bot_api_secret_token
    )
