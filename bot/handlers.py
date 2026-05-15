"""
Telegram-обработчики для трёх Avito Zero-Loss инструментов.
Аудитор + Оценщик + Копирайтер. История и список товаров — поверх SQLite.
"""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command

from bot.keyboards import (
    get_main_menu,
    get_back_menu,
    get_audit_result_menu,
    get_evaluate_result_menu,
    get_copywrite_result_menu,
    get_history_list_menu,
    get_audit_view_menu,
    get_products_list_menu,
    get_product_view_menu,
)
from bot.states import MainStates, AuditStates, EvaluateStates, CopywriteStates
from utils import log_event, log_error, logger
from config import settings
from src.services.llm import run_audit, run_evaluate, run_copywrite
from database import (
    upsert_user,
    save_audit,
    get_audits,
    get_audit_by_id,
    delete_audit,
    save_product,
    get_products,
    get_product_by_id,
    delete_product,
)

router = Router()


# ============================================================================
# Edge case helpers
# ============================================================================

MIN_TEXT_LEN = 20
MAX_TEXT_LEN = 8000   # обрезаем длиннее
MIN_PRODUCT_NAME = 2
MAX_PRODUCT_NAME = 200
TG_CHUNK = 4000       # лимит одного Telegram-сообщения


def _trim_long_text(text: str) -> str:
    """Обрезает текст до MAX_TEXT_LEN символов."""
    if len(text) <= MAX_TEXT_LEN:
        return text
    return text[:MAX_TEXT_LEN] + "\n\n[…текст обрезан до 8000 символов]"


def _split_text(text: str, max_len: int = TG_CHUNK) -> list[str]:
    if len(text) <= max_len:
        return [text]
    chunks = []
    while text:
        if len(text) <= max_len:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, max_len)
        if split_at == -1:
            split_at = max_len
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


async def safe_edit_text(message, text: str, reply_markup=None, parse_mode=None):
    """edit_text с фоллбэком на delete+answer (для фото-сообщений и ошибок)."""
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception:
        try:
            await message.delete()
        except Exception:
            pass
        await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)


async def _send_chunked(message, text: str, last_markup=None):
    """Отправляет длинный ответ LLM, добавляя клавиатуру только к последнему чанку."""
    chunks = _split_text(text)
    for i, chunk in enumerate(chunks):
        kb = last_markup if i == len(chunks) - 1 else None
        await message.answer(chunk, reply_markup=kb)


def _no_api_key_message():
    return (
        "🔑 <b>OPENROUTER_API_KEY не задан.</b>\n\n"
        "Открой файл <code>.env</code> и вставь ключ:\n"
        "<code>OPENROUTER_API_KEY=sk-or-v1-...</code>"
    )


# ============================================================================
# /start, /help
# ============================================================================

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    user_id = message.from_user.id
    log_event(user_id, "START_COMMAND")
    await upsert_user(user_id, message.from_user.username)
    await state.set_state(MainStates.main_menu)
    await message.answer(
        "👋 Привет! Я Avito Zero-Loss конвейер.\n\n"
        "Три инструмента в одном:\n"
        "🔍 <b>Аудит</b> — разбор чужих объявлений\n"
        "💰 <b>Оценка</b> — вилка цен (Склад / Эксперт)\n"
        "✏️ <b>Копирайт</b> — два варианта объявлений (Блогер + Народный)",
        reply_markup=get_main_menu(),
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    user_id = message.from_user.id
    log_event(user_id, "HELP_COMMAND")
    await message.answer(
        "🤖 <b>Как пользоваться:</b>\n\n"
        "🔍 <b>Аудит</b> → пришли текст чужого объявления → разбор Zero-Loss\n"
        "💰 <b>Оценка</b> → пришли название товара → две цены (Склад / Эксперт)\n"
        "✏️ <b>Копирайт</b> → пришли название товара → два варианта текста\n"
        "📊 <b>История</b> → последние аудиты\n"
        "⚙️ <b>Мои товары</b> → сохранённые тексты\n\n"
        "/start — вернуться в меню",
        reply_markup=get_main_menu(),
        parse_mode="HTML",
    )


# ============================================================================
# Возврат в меню
# ============================================================================

@router.callback_query(F.data == "back_to_menu")
async def cb_back_to_menu(query: CallbackQuery, state: FSMContext):
    await query.answer()
    log_event(query.from_user.id, "BACK_TO_MENU")
    await state.set_state(MainStates.main_menu)
    await safe_edit_text(query.message, "👋 Главное меню:", reply_markup=get_main_menu())


# ============================================================================
# 🔍 Аудит
# ============================================================================

@router.callback_query(F.data == "audit_mode")
async def cb_audit_mode(query: CallbackQuery, state: FSMContext):
    await query.answer()
    log_event(query.from_user.id, "AUDIT_CLICKED")
    await state.set_state(AuditStates.waiting_for_text)
    await safe_edit_text(
        query.message,
        "🔍 Пришли текст чужого объявления — найду все слабые места:",
        reply_markup=get_back_menu(),
    )


@router.message(AuditStates.waiting_for_text)
async def process_audit_text(message: Message, state: FSMContext):
    user_id = message.from_user.id

    if not message.text:
        await message.answer("❌ Пришли текст объявления (не фото и не файл).")
        return

    audit_text = message.text.strip()
    if len(audit_text) < MIN_TEXT_LEN:
        await message.answer(f"❌ Текст слишком короткий (минимум {MIN_TEXT_LEN} символов).")
        return

    audit_text = _trim_long_text(audit_text)
    log_event(user_id, "AUDIT_TEXT_RECEIVED", {"length": len(audit_text)})
    await state.set_state(AuditStates.reviewing_audit)

    if not settings.OPENROUTER_API_KEY:
        await message.answer(_no_api_key_message(), parse_mode="HTML", reply_markup=get_back_menu())
        await state.set_state(AuditStates.waiting_for_text)
        return

    progress = await message.answer("⏳ Анализирую по методологии Zero-Loss…")

    result_text, success = await run_audit(audit_text, settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL)

    try:
        await progress.delete()
    except Exception:
        pass

    if success:
        log_event(user_id, "AUDIT_COMPLETE", {"result_len": len(result_text)})
        await save_audit(user_id, audit_text, result_text)
        await _send_chunked(message, result_text, last_markup=get_audit_result_menu())
    else:
        log_error(user_id, f"Audit failed: {result_text}")
        await message.answer(result_text, reply_markup=get_back_menu())
        await state.set_state(AuditStates.waiting_for_text)


# ============================================================================
# 💰 Оценщик
# ============================================================================

@router.callback_query(F.data == "evaluate_mode")
async def cb_evaluate_mode(query: CallbackQuery, state: FSMContext):
    await query.answer()
    log_event(query.from_user.id, "EVALUATE_CLICKED")
    await state.set_state(EvaluateStates.waiting_for_product)
    await safe_edit_text(
        query.message,
        "💰 Пришли <b>название товара</b> — рассчитаю вилку цен.\n\n"
        "Пример: <i>Зарядка Rocoren 10000mAh 22.5W</i>",
        reply_markup=get_back_menu(),
        parse_mode="HTML",
    )


@router.message(EvaluateStates.waiting_for_product)
async def process_evaluate(message: Message, state: FSMContext):
    user_id = message.from_user.id

    if not message.text:
        await message.answer("❌ Пришли название товара текстом.")
        return

    product_name = message.text.strip()
    if not (MIN_PRODUCT_NAME <= len(product_name) <= MAX_PRODUCT_NAME):
        await message.answer(f"❌ Название должно быть от {MIN_PRODUCT_NAME} до {MAX_PRODUCT_NAME} символов.")
        return

    log_event(user_id, "EVALUATE_PRODUCT", {"name": product_name[:50]})

    if not settings.OPENROUTER_API_KEY:
        await message.answer(_no_api_key_message(), parse_mode="HTML", reply_markup=get_back_menu())
        return

    progress = await message.answer("⏳ Анализирую рыночные цены…")

    result_text, success = await run_evaluate(
        product_name, settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL
    )

    try:
        await progress.delete()
    except Exception:
        pass

    if success:
        log_event(user_id, "EVALUATE_COMPLETE", {"result_len": len(result_text)})
        await _send_chunked(message, result_text, last_markup=get_evaluate_result_menu())
        await state.set_state(MainStates.main_menu)
    else:
        log_error(user_id, f"Evaluate failed: {result_text}")
        await message.answer(result_text, reply_markup=get_back_menu())


# ============================================================================
# ✏️ Копирайтер
# ============================================================================

@router.callback_query(F.data == "copywrite_mode")
async def cb_copywrite_mode(query: CallbackQuery, state: FSMContext):
    await query.answer()
    log_event(query.from_user.id, "COPYWRITE_CLICKED")
    await state.set_state(CopywriteStates.waiting_for_product)
    await safe_edit_text(
        query.message,
        "✏️ Пришли <b>название товара</b> — напишу два варианта объявления:\n"
        "Вариант А (Блогер) и Вариант Б (Народный).\n\n"
        "Пример: <i>Зарядка Rocoren 10000mAh 22.5W</i>",
        reply_markup=get_back_menu(),
        parse_mode="HTML",
    )


@router.message(CopywriteStates.waiting_for_product)
async def process_copywrite(message: Message, state: FSMContext):
    user_id = message.from_user.id

    if not message.text:
        await message.answer("❌ Пришли название товара текстом.")
        return

    product_name = message.text.strip()
    if not (MIN_PRODUCT_NAME <= len(product_name) <= MAX_PRODUCT_NAME):
        await message.answer(f"❌ Название должно быть от {MIN_PRODUCT_NAME} до {MAX_PRODUCT_NAME} символов.")
        return

    log_event(user_id, "COPYWRITE_PRODUCT", {"name": product_name[:50]})

    if not settings.OPENROUTER_API_KEY:
        await message.answer(_no_api_key_message(), parse_mode="HTML", reply_markup=get_back_menu())
        return

    progress = await message.answer("⏳ Пишу два варианта объявления…")

    result_text, success = await run_copywrite(
        product_name, settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL
    )

    try:
        await progress.delete()
    except Exception:
        pass

    if success:
        log_event(user_id, "COPYWRITE_COMPLETE", {"result_len": len(result_text)})
        # Сохраняем в FSM, чтобы кнопка «Сохранить в товары» подхватила
        await state.update_data(last_product_name=product_name, last_copywrite_result=result_text)
        await state.set_state(CopywriteStates.viewing_result)
        await _send_chunked(message, result_text, last_markup=get_copywrite_result_menu())
    else:
        log_error(user_id, f"Copywrite failed: {result_text}")
        await message.answer(result_text, reply_markup=get_back_menu())


@router.callback_query(F.data == "copywrite_save")
async def cb_copywrite_save(query: CallbackQuery, state: FSMContext):
    await query.answer("Сохраняю…")
    user_id = query.from_user.id

    data = await state.get_data()
    name = data.get("last_product_name")
    text = data.get("last_copywrite_result")

    if not name or not text:
        await query.message.answer("⚠️ Нечего сохранять — сгенерируй текст заново.", reply_markup=get_main_menu())
        await state.set_state(MainStates.main_menu)
        return

    product_id = await save_product(
        user_id=user_id,
        name=name,
        strategy="both",
        text_blogger=text,
        text_warehouse=text,
    )
    log_event(user_id, "PRODUCT_SAVED", {"id": product_id, "name": name[:50]})
    await query.message.answer(
        f"✅ Сохранено в «Мои товары» (#{product_id}).",
        reply_markup=get_main_menu(),
    )
    await state.set_state(MainStates.main_menu)


@router.callback_query(F.data == "copywrite_retry")
async def cb_copywrite_retry(query: CallbackQuery, state: FSMContext):
    await query.answer()
    data = await state.get_data()
    name = data.get("last_product_name")

    if not name:
        await safe_edit_text(query.message, "✏️ Пришли название товара:", reply_markup=get_back_menu())
        await state.set_state(CopywriteStates.waiting_for_product)
        return

    log_event(query.from_user.id, "COPYWRITE_RETRY", {"name": name[:50]})
    progress = await query.message.answer("⏳ Переписываю заново…")

    result_text, success = await run_copywrite(
        name, settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL
    )

    try:
        await progress.delete()
    except Exception:
        pass

    if success:
        await state.update_data(last_copywrite_result=result_text)
        await _send_chunked(query.message, result_text, last_markup=get_copywrite_result_menu())
    else:
        await query.message.answer(result_text, reply_markup=get_back_menu())


# ============================================================================
# 📊 История аудитов
# ============================================================================

@router.callback_query(F.data == "history_audits")
async def cb_history(query: CallbackQuery, state: FSMContext):
    await query.answer()
    user_id = query.from_user.id
    log_event(user_id, "HISTORY_OPENED")

    audits = await get_audits(user_id, limit=10)
    if not audits:
        await safe_edit_text(
            query.message,
            "📭 История пуста. Сделай первый аудит — и он появится здесь.",
            reply_markup=get_main_menu(),
        )
        return

    await safe_edit_text(
        query.message,
        f"📊 Последние аудиты ({len(audits)}):",
        reply_markup=get_history_list_menu(audits),
    )


@router.callback_query(F.data.startswith("audit_view:"))
async def cb_audit_view(query: CallbackQuery):
    await query.answer()
    user_id = query.from_user.id
    audit_id = int(query.data.split(":", 1)[1])

    audit = await get_audit_by_id(audit_id, user_id)
    if not audit:
        await query.message.answer("⚠️ Аудит не найден.", reply_markup=get_main_menu())
        return

    log_event(user_id, "AUDIT_VIEWED", {"id": audit_id})
    header = f"📋 Аудит #{audit['id']} от {audit['created_at']}\n\n"
    body = audit["result"] or "(пустой результат)"
    await _send_chunked(query.message, header + body, last_markup=get_audit_view_menu(audit_id))


@router.callback_query(F.data.startswith("audit_del:"))
async def cb_audit_del(query: CallbackQuery):
    user_id = query.from_user.id
    audit_id = int(query.data.split(":", 1)[1])
    deleted = await delete_audit(audit_id, user_id)
    if deleted:
        await query.answer("Удалено")
        log_event(user_id, "AUDIT_DELETED", {"id": audit_id})
    else:
        await query.answer("Не найдено", show_alert=True)

    audits = await get_audits(user_id, limit=10)
    if not audits:
        await safe_edit_text(query.message, "📭 История пуста.", reply_markup=get_main_menu())
    else:
        await safe_edit_text(
            query.message,
            f"📊 Последние аудиты ({len(audits)}):",
            reply_markup=get_history_list_menu(audits),
        )


# ============================================================================
# ⚙️ Мои товары
# ============================================================================

@router.callback_query(F.data == "my_products")
async def cb_products(query: CallbackQuery):
    await query.answer()
    user_id = query.from_user.id
    log_event(user_id, "PRODUCTS_OPENED")

    products = await get_products(user_id, limit=10)
    if not products:
        await safe_edit_text(
            query.message,
            "📦 Список товаров пуст. Сгенерируй объявление и сохрани — оно появится здесь.",
            reply_markup=get_main_menu(),
        )
        return

    await safe_edit_text(
        query.message,
        f"⚙️ Сохранённые товары ({len(products)}):",
        reply_markup=get_products_list_menu(products),
    )


@router.callback_query(F.data.startswith("product_view:"))
async def cb_product_view(query: CallbackQuery):
    await query.answer()
    user_id = query.from_user.id
    product_id = int(query.data.split(":", 1)[1])

    product = await get_product_by_id(product_id, user_id)
    if not product:
        await query.message.answer("⚠️ Товар не найден.", reply_markup=get_main_menu())
        return

    log_event(user_id, "PRODUCT_VIEWED", {"id": product_id})
    header = f"📦 Товар #{product['id']}: <b>{product['name']}</b>\n{product['created_at']}\n\n"
    body = product.get("text_blogger") or product.get("text_warehouse") or "(тексты не сохранены)"
    await query.message.answer(header, parse_mode="HTML")
    await _send_chunked(query.message, body, last_markup=get_product_view_menu(product_id))


@router.callback_query(F.data.startswith("product_del:"))
async def cb_product_del(query: CallbackQuery):
    user_id = query.from_user.id
    product_id = int(query.data.split(":", 1)[1])
    deleted = await delete_product(product_id, user_id)
    if deleted:
        await query.answer("Удалено")
        log_event(user_id, "PRODUCT_DELETED", {"id": product_id})
    else:
        await query.answer("Не найдено", show_alert=True)

    products = await get_products(user_id, limit=10)
    if not products:
        await safe_edit_text(query.message, "📦 Список товаров пуст.", reply_markup=get_main_menu())
    else:
        await safe_edit_text(
            query.message,
            f"⚙️ Сохранённые товары ({len(products)}):",
            reply_markup=get_products_list_menu(products),
        )
