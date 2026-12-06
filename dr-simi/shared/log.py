"""
Human-readable logs for the demo:  [14:02:31] [hands] gate 1: pill 2/2
"""
import logging
import sys


def get_logger(service: str, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(f"drsimi.{service}")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(f"[%(asctime)s] [{service}] %(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False
    return logger
