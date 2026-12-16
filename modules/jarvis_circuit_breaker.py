import time
import logging
import threading
from enum import Enum
from typing import Callable, Any

logger = logging.getLogger("CircuitBreaker")
if not logger.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s [CIRCUIT-BREAKER] %(message)s"))
    logger.addHandler(h)
    logger.setLevel(logging.INFO)

class CircuitState(Enum):
    CLOSED = "CLOSED"       
    OPEN = "OPEN"           
    HALF_OPEN = "HALF_OPEN" 

class CircuitOpenException(Exception):
    pass

class APICircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_timeout: int = 60):
        """
        :param failure_threshold: Number of consecutive failures before tripping to OPEN.
        :param recovery_timeout: Seconds to wait in OPEN state before trying HALF_OPEN.
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0.0
        self._lock = threading.Lock()

    def call(self, func: Callable, *args, **kwargs) -> Any:
        with self._lock:
            if self.state == CircuitState.OPEN:
                elapsed = time.time() - self.last_failure_time
                if elapsed > self.recovery_timeout:
                    logger.info("Circuit switching to HALF_OPEN. Testing endpoint...")
                    self.state = CircuitState.HALF_OPEN
                else:
                    remaining = int(self.recovery_timeout - elapsed)
                    raise CircuitOpenException(f"Circuit is OPEN. Fast-failing. Cooldown: {remaining}s")

        try:
            result = func(*args, **kwargs)
            with self._lock:
                if self.state == CircuitState.HALF_OPEN:
                    logger.info("Endpoint recovered. Circuit switching to CLOSED.")
                    self._reset_unlocked()
                elif self.failure_count > 0:
                    self.failure_count = 0
            return result
        except Exception as e:
            self._handle_failure(e)
            raise e

    def _handle_failure(self, error: Exception):
        err_str = str(error).lower()
        is_transient = any(code in err_str for code in ["429", "503", "502", "504", "rate limit", "timeout", "connection"])
        with self._lock:
            if is_transient or self.state == CircuitState.HALF_OPEN:
                self.failure_count += 1
                self.last_failure_time = time.time()
                logger.warning(f"Endpoint failure recorded ({self.failure_count}/{self.failure_threshold}): {error}")

                if self.state == CircuitState.HALF_OPEN or (
                    self.state == CircuitState.CLOSED and self.failure_count >= self.failure_threshold
                ):
                    self.state = CircuitState.OPEN
                    logger.error(f"CIRCUIT BREAKER TRIPPED! State is now OPEN for {self.recovery_timeout} seconds.")

    def _reset_unlocked(self):
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0.0

    def reset(self):
        with self._lock:
            self._reset_unlocked()

groq_breaker = APICircuitBreaker(failure_threshold=3, recovery_timeout=15)
