import asyncio
import signal
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from fastapi import FastAPI
import uvicorn

from config import settings
from server import app as fastapi_app, set_bot_and_dispatcher, shutdown as server_shutdown
from bot.handlers import router
from database import init_db
from utils import logger

# Инициализация
bot: Bot = None
dp: Dispatcher = None

async def on_startup(bot: Bot):
    """Инициализация при старте"""
    logger.info("🚀 Bot starting...")
    logger.info(f"Mode: {settings.MODE}")
    await init_db()
    await bot.set_my_commands([
        BotCommand(command="start", description="🚀 Запустить бота / главное меню"),
        BotCommand(command="help", description="🤖 Как пользоваться"),
    ])
    logger.info("✅ Bot commands registered")

async def on_shutdown(bot: Bot):
    """Завершение при выключении"""
    logger.info("🔴 Bot shutting down...")
    await bot.session.close()
    logger.info("✅ Bot shutdown complete")

async def run_bot_polling():
    """Запуск бота в режиме polling (для dev)"""
    global bot, dp

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Регистрируем обработчики
    dp.include_router(router)

    # Регистрируем middleware для логирования
    @dp.message.middleware()
    async def logging_middleware(handler, message, data):
        logger.info(f"Message from {message.from_user.id}: {message.text[:50] if message.text else 'no text'}")
        return await handler(message, data)

    # Жизненный цикл
    await on_startup(bot)

    try:
        logger.info("🔵 Bot polling started...")
        await dp.start_polling(bot)
    except asyncio.CancelledError:
        logger.info("Polling cancelled")
    finally:
        await on_shutdown(bot)

async def run_bot_webhook():
    """Запуск бота в режиме webhook (для production)"""
    global bot, dp

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Регистрируем обработчики
    dp.include_router(router)

    # Передаем bot и dp в server
    await set_bot_and_dispatcher(bot, dp)

    await on_startup(bot)
    logger.info("🔵 Bot webhook mode ready")

async def start_fastapi():
    """Запуск FastAPI сервера"""
    config = uvicorn.Config(
        fastapi_app,
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        log_level="info"
    )
    server = uvicorn.Server(config)

    logger.info(f"📡 FastAPI server starting on {settings.SERVER_HOST}:{settings.SERVER_PORT}")
    await server.serve()

async def main():
    """Главная функция"""
    try:
        if settings.MODE == "polling":
            logger.info("Starting in POLLING mode (for local development)")
            await run_bot_polling()
        elif settings.MODE == "webhook":
            logger.info("Starting in WEBHOOK mode (for production)")
            # Запускаем FastAPI и webhook
            await asyncio.gather(
                start_fastapi(),
                run_bot_webhook()
            )
        else:
            raise ValueError(f"Unknown MODE: {settings.MODE}")
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Application stopped")
