"""
Настройка логирования для backend
"""
import logging
import os


def setup_logger(name: str) -> logging.Logger:
    """
    Создаёт и настраивает логгер.
    
    Args:
        name: Имя логгера (обычно __name__)
    
    Returns:
        Настроенный объект Logger
    """
    logger = logging.getLogger(name)
    
    # Если логгер уже настроен — возвращаем
    if logger.handlers:
        return logger
    
    logger.setLevel(logging.INFO)
    
    # Формат сообщений
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Хендлер для вывода в консоль
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # Хендлер для записи в файл
    log_dir = os.environ.get('LOG_DIR', '/tmp/logs')
    os.makedirs(log_dir, exist_ok=True)
    
    file_handler = logging.FileHandler(f'{log_dir}/backend.log')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger
