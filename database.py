"""
Async SQLite слой через aiosqlite.
WAL mode + busy_timeout 30000 — защита от 'database is locked' при параллельных запросах.
"""

import aiosqlite
from config import settings
from utils import logger


async def init_db():
    """Создаёт таблицы и включает WAL. Вызывается один раз на старте бота."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA busy_timeout=30000")

        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                strategy TEXT,
                price_warehouse INTEGER,
                price_expert INTEGER,
                text_blogger TEXT,
                text_warehouse TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                analyzed_text TEXT NOT NULL,
                result TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.commit()
    logger.info(f"Database initialized at {settings.DATABASE_PATH}")


async def upsert_user(user_id: int, username: str | None = None) -> None:
    """Добавляет пользователя или игнорирует если уже есть."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
            (user_id, username),
        )
        await db.commit()


async def save_audit(user_id: int, analyzed_text: str, result: str) -> int:
    """Сохраняет результат аудита. Возвращает id записи."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO audits (user_id, analyzed_text, result) VALUES (?, ?, ?)",
            (user_id, analyzed_text, result),
        )
        await db.commit()
        return cursor.lastrowid


async def get_audits(user_id: int, limit: int = 10) -> list[dict]:
    """Последние N аудитов пользователя (от свежих к старым)."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, analyzed_text, result, created_at "
            "FROM audits WHERE user_id = ? "
            "ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_audit_by_id(audit_id: int, user_id: int) -> dict | None:
    """Один аудит по id (с проверкой владельца)."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, analyzed_text, result, created_at "
            "FROM audits WHERE id = ? AND user_id = ?",
            (audit_id, user_id),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_product(
    user_id: int,
    name: str,
    strategy: str | None = None,
    price_warehouse: int | None = None,
    price_expert: int | None = None,
    text_blogger: str | None = None,
    text_warehouse: str | None = None,
) -> int:
    """Сохраняет товар. Возвращает id."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO products "
            "(user_id, name, strategy, price_warehouse, price_expert, text_blogger, text_warehouse) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, name, strategy, price_warehouse, price_expert, text_blogger, text_warehouse),
        )
        await db.commit()
        return cursor.lastrowid


async def get_products(user_id: int, limit: int = 10) -> list[dict]:
    """Последние N товаров пользователя."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, name, strategy, price_warehouse, price_expert, "
            "text_blogger, text_warehouse, created_at "
            "FROM products WHERE user_id = ? "
            "ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_product_by_id(product_id: int, user_id: int) -> dict | None:
    """Один товар по id (с проверкой владельца)."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, name, strategy, price_warehouse, price_expert, "
            "text_blogger, text_warehouse, created_at "
            "FROM products WHERE id = ? AND user_id = ?",
            (product_id, user_id),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def delete_product(product_id: int, user_id: int) -> bool:
    """Удаляет товар. True если удалено."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM products WHERE id = ? AND user_id = ?",
            (product_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0


async def delete_audit(audit_id: int, user_id: int) -> bool:
    """Удаляет аудит. True если удалено."""
    async with aiosqlite.connect(settings.DATABASE_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM audits WHERE id = ? AND user_id = ?",
            (audit_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0
