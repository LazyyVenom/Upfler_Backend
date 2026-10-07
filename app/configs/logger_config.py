import logging
import os
import sys
from logging import Logger
from logging.handlers import RotatingFileHandler

from app.configs.config import settings

logger: Logger = logging.getLogger("my_fastapi_app")
logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)
logger.propagate = False

if not logger.handlers:
    formatter = logging.Formatter(
        "%(asctime)s.%(msecs)03d - %(levelname)s - [%(module)s] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    log_file_path = os.path.join(settings.BASE_DIR, "logs/app.log")
    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    file_handler = RotatingFileHandler(log_file_path, maxBytes=10**7, backupCount=5)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
