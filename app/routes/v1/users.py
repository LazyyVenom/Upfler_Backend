from fastapi import APIRouter
from app.configs.logger_config import logger
import logging

logger.log(logging.INFO,"STARTING THE APP")

router = APIRouter(prefix="/user", tags=["Users"])