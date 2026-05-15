from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from config import settings
from utils import logger
import asyncio

app = FastAPI(title="Product Bot API")

# Будет инициализирован в main.py
bot: Bot = None
dp: Dispatcher = None

@app.get("/health")
async def health_check():
    """Health check endpoint для мониторинга на сервере"""
    return {"status": "ok", "bot_token": "***" if settings.BOT_TOKEN else "missing"}

@app.post("/webhook")
async def webhook(request: Request):
    """Webhook endpoint для получения обновлений от Telegram (ЭТАП - Production)"""
    if not settings.BOT_TOKEN:
        return JSONResponse({"error": "Bot not configured"}, status_code=400)

    update_data = await request.json()
    update = Update(**update_data)

    # Отправляем обновление в диспетчер
    await dp.feed_update(bot, update)

    return {"ok": True}

async def set_bot_and_dispatcher(_bot: Bot, _dp: Dispatcher):
    """Устанавливает глобальные bot и dp"""
    global bot, dp
    bot = _bot
    dp = _dp
    logger.info(f"Bot and Dispatcher set in server module")

async def shutdown():
    """Graceful shutdown"""
    logger.info("Shutting down FastAPI server...")
    if bot:
        await bot.session.close()
