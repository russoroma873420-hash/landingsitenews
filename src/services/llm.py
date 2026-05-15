"""
OpenRouter LLM-клиент. Три инструмента: Аудитор, Оценщик, Копирайтер.
Все промпты лежат в src/prompts/ как .txt файлы.
"""

import json
import httpx
from pathlib import Path
from utils import logger

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


def _load_prompt(filename: str) -> str:
    """Читает промпт из src/prompts/."""
    path = PROMPTS_DIR / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        logger.error(f"Prompt file not found: {path}")
        return "Ты — помощник для анализа и генерации текстов рекламных объявлений на Avito."


async def _call_openrouter(
    system_prompt: str,
    user_message: str,
    api_key: str,
    model: str,
    max_tokens: int = 1500,
) -> tuple[str, bool]:
    """Низкоуровневый вызов OpenRouter. Все три инструмента ходят через него."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.7,
        "max_tokens": max_tokens,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json; charset=utf-8",
        "HTTP-Referer": "https://t.me/avito_aihelper_bot",
        "X-Title": "Avito AI",
    }

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(OPENROUTER_API_URL, content=body, headers=headers)
            response.raise_for_status()
            data = response.json()

        result = data["choices"][0]["message"]["content"].strip()
        logger.info(f"OpenRouter response: {len(result)} chars")
        return result, True

    except httpx.HTTPStatusError as e:
        logger.error(f"OpenRouter HTTP error {e.response.status_code}: {e.response.text}")
        return _error_message(e.response.status_code), False
    except httpx.TimeoutException:
        logger.error("OpenRouter request timed out")
        return "⏱ Нейросеть не ответила за 60 секунд. Попробуй ещё раз.", False
    except Exception as e:
        logger.error(f"OpenRouter unexpected error: {e}")
        return "⚠️ Непредвиденная ошибка при обращении к ИИ.", False


def _error_message(status_code: int) -> str:
    if status_code == 401:
        return "🔑 Неверный OPENROUTER_API_KEY. Проверь ключ в файле .env."
    if status_code == 402:
        return "💳 Недостаточно кредитов на OpenRouter. Пополни баланс."
    if status_code == 429:
        return "⏳ Слишком много запросов. Подожди минуту и попробуй снова."
    return f"❌ Ошибка API OpenRouter (код {status_code}). Попробуй позже."


async def run_audit(ad_text: str, api_key: str, model: str) -> tuple[str, bool]:
    """Аудитор — Zero-Loss разбор чужого объявления."""
    system_prompt = _load_prompt("PROMPT_AUDITOR.txt")
    user_message = (
        f"Проведи аудит следующего объявления по методологии Zero-Loss:\n\n"
        f"---\n{ad_text}\n---"
    )
    logger.info(f"AUDIT request: model={model}, text_len={len(ad_text)}")
    return await _call_openrouter(system_prompt, user_message, api_key, model, max_tokens=1500)


async def run_evaluate(product_name: str, api_key: str, model: str) -> tuple[str, bool]:
    """Оценщик — вилка цен (Склад / Эксперт)."""
    system_prompt = _load_prompt("PROMPT_EVALUATOR.txt")
    user_message = f"Товар: {product_name}\n\nДай вилку цен по шаблону."
    logger.info(f"EVALUATE request: model={model}, product='{product_name[:50]}'")
    return await _call_openrouter(system_prompt, user_message, api_key, model, max_tokens=800)


async def run_copywrite(product_name: str, api_key: str, model: str) -> tuple[str, bool]:
    """Копирайтер — два варианта объявления (Блогер + Склад) одним ответом."""
    system_prompt = _load_prompt("PROMPT_COPYWRITER.txt")
    user_message = (
        f"Товар: {product_name}\n\n"
        f"Напиши Вариант А (Блогер) и Вариант Б (Народный) по шаблону."
    )
    logger.info(f"COPYWRITE request: model={model}, product='{product_name[:50]}'")
    return await _call_openrouter(system_prompt, user_message, api_key, model, max_tokens=2000)
