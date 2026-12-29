import logging
import random
import time
from collections.abc import Callable

from openai import APIConnectionError, APITimeoutError, InternalServerError, RateLimitError

logger = logging.getLogger(__name__)

RETRYABLE_ERRORS = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)


def with_retry(
    fn: Callable,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 8.0,
    sleep_fn=None,
    random_fn=None,
) -> Callable:
    sleep = sleep_fn or time.sleep
    jitter = random_fn or random.uniform

    def wrapped(*args, **kwargs):
        for attempt in range(1, max_attempts + 1):
            try:
                return fn(*args, **kwargs)
            except RETRYABLE_ERRORS as err:
                if attempt == max_attempts:
                    raise
                delay = min(base_delay * 2 ** (attempt - 1), max_delay) + jitter(0, 0.2)
                logger.warning(
                    "LLM attempt %d/%d failed: %s, retry in %.2fs",
                    attempt, max_attempts, type(err).__name__, delay,
                    extra={"attempt": attempt, "error_type": type(err).__name__, "wait_s": round(delay, 2)},
                )
                sleep(delay)
    return wrapped
