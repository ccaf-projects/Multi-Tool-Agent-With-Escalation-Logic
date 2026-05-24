import asyncio
import random
from typing import Callable, Awaitable, TypeVar

from .config import MAX_RETRIES, RETRY_BASE_DELAY, RETRY_MAX_DELAY

T = TypeVar("T")

TRANSIENT_CATEGORIES = {"transient", "dependency"}


class AgentError(Exception):
    def __init__(self, category: str, description: str, is_retryable: bool = False, original: Exception = None):
        super().__init__(description)
        self.category = category
        self.description = description
        self.is_retryable = is_retryable
        self.original = original

    def to_dict(self) -> dict:
        return {
            "success": False,
            "error": {
                "errorCategory": self.category,
                "isRetryable": self.is_retryable,
                "description": self.description,
            },
        }


class ToolValidationError(AgentError):
    def __init__(self, description: str):
        super().__init__(category="validation", description=description, is_retryable=False)


class PermissionError(AgentError):
    def __init__(self, description: str):
        super().__init__(category="permission", description=description, is_retryable=False)


class BusinessRuleViolation(AgentError):
    def __init__(self, description: str):
        super().__init__(category="business_rule", description=description, is_retryable=False)


class DependencyError(AgentError):
    def __init__(self, description: str):
        super().__init__(category="dependency", description=description, is_retryable=True)


class TransientError(AgentError):
    def __init__(self, description: str):
        super().__init__(category="transient", description=description, is_retryable=True)


class MaxStepsExceeded(Exception):
    pass


def classify_error(exc: Exception) -> str:
    if isinstance(exc, AgentError):
        return exc.category

    try:
        import anthropic
        if isinstance(exc, (anthropic.APITimeoutError, anthropic.APIConnectionError)):
            return "transient"
        if isinstance(exc, anthropic.RateLimitError):
            return "transient"
        if isinstance(exc, anthropic.InternalServerError):
            return "transient"
        if isinstance(exc, (anthropic.PermissionDeniedError, anthropic.AuthenticationError)):
            return "permission"
        if isinstance(exc, anthropic.BadRequestError):
            return "validation"
    except ImportError:
        pass

    if isinstance(exc, TimeoutError):
        return "transient"
    if isinstance(exc, ConnectionError):
        return "transient"
    if isinstance(exc, PermissionError):
        return "permission"
    if isinstance(exc, ValueError):
        return "validation"

    return "transient"


async def async_retry(
    coro_factory: Callable[[], Awaitable[T]],
    max_retries: int = MAX_RETRIES,
    base_delay: float = RETRY_BASE_DELAY,
    max_delay: float = RETRY_MAX_DELAY,
) -> tuple[T, int]:
    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            result = await coro_factory()
            return result, attempt
        except Exception as exc:
            last_exc = exc
            category = classify_error(exc)
            if category not in TRANSIENT_CATEGORIES or attempt == max_retries:
                raise AgentError(
                    category=category,
                    description=str(exc),
                    is_retryable=(category in TRANSIENT_CATEGORIES),
                    original=exc,
                ) from exc
            delay = min(base_delay * (2 ** attempt) + random.uniform(0, 0.5), max_delay)
            await asyncio.sleep(delay)
    raise last_exc
