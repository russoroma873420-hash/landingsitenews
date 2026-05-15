from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_main_menu() -> InlineKeyboardMarkup:
    """Главное меню — 5 кнопок (3 инструмента + история + товары)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Аудит объявления", callback_data="audit_mode")],
        [InlineKeyboardButton(text="💰 Оценить цену", callback_data="evaluate_mode")],
        [InlineKeyboardButton(text="✏️ Написать объявление", callback_data="copywrite_mode")],
        [InlineKeyboardButton(text="📊 История аудитов", callback_data="history_audits")],
        [InlineKeyboardButton(text="⚙️ Мои товары", callback_data="my_products")],
    ])


def get_back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад в меню", callback_data="back_to_menu")],
    ])


def get_audit_result_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Проверить другое объявление", callback_data="audit_mode")],
        [InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")],
    ])


def get_evaluate_result_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Оценить ещё товар", callback_data="evaluate_mode")],
        [InlineKeyboardButton(text="✏️ Написать объявление", callback_data="copywrite_mode")],
        [InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")],
    ])


def get_copywrite_result_menu() -> InlineKeyboardMarkup:
    """После генерации текста — сохранить или переписать."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💾 Сохранить в товары", callback_data="copywrite_save")],
        [InlineKeyboardButton(text="🔄 Переписать", callback_data="copywrite_retry")],
        [InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")],
    ])


def get_history_list_menu(audits: list[dict]) -> InlineKeyboardMarkup:
    """Список аудитов — каждый кликается для просмотра."""
    rows = []
    for audit in audits:
        preview = (audit["analyzed_text"] or "")[:30].replace("\n", " ")
        rows.append([
            InlineKeyboardButton(
                text=f"#{audit['id']} • {preview}…",
                callback_data=f"audit_view:{audit['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_audit_view_menu(audit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"audit_del:{audit_id}")],
        [InlineKeyboardButton(text="← К истории", callback_data="history_audits")],
        [InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")],
    ])


def get_products_list_menu(products: list[dict]) -> InlineKeyboardMarkup:
    """Список товаров — каждый кликается для просмотра."""
    rows = []
    for p in products:
        name = (p["name"] or "")[:35]
        rows.append([
            InlineKeyboardButton(
                text=f"#{p['id']} • {name}",
                callback_data=f"product_view:{p['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_product_view_menu(product_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Удалить товар", callback_data=f"product_del:{product_id}")],
        [InlineKeyboardButton(text="← К списку товаров", callback_data="my_products")],
        [InlineKeyboardButton(text="← Главное меню", callback_data="back_to_menu")],
    ])
