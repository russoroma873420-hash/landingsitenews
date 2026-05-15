import logging
from datetime import datetime

def setup_logging():
    """Настройка логирования с временными метками"""
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    return logging.getLogger(__name__)

logger = setup_logging()

def log_event(user_id: int, action: str, details: dict = None):
    """Логирование события пользователя"""
    details_str = f" | {details}" if details else ""
    logger.info(f"User {user_id} → {action}{details_str}")

def log_error(user_id: int, error: str):
    """Логирование ошибок"""
    logger.error(f"User {user_id} ERROR: {error}")
