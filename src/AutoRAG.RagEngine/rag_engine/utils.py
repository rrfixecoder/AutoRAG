import time
import logging
import requests

logger = logging.getLogger(__name__)

def requests_post_with_retry(url: str, max_retries: int = 3, backoff_factor: float = 2.0, initial_delay: float = 1.0, **kwargs) -> requests.Response:
    """
    Sends a HTTP POST request to the specified URL with connection retries and exponential backoff.
    """
    last_err = None
    if "timeout" not in kwargs:
        kwargs["timeout"] = 30.0

    for attempt in range(1, max_retries + 1):
        try:
            response = requests.post(url, **kwargs)
            response.raise_for_status()
            return response
        except (requests.RequestException, Exception) as e:
            last_err = e
            if attempt < max_retries:
                delay = initial_delay * (backoff_factor ** (attempt - 1))
                logger.warning(
                    f"Request to {url} failed: {e}. Retrying in {delay:.1f}s (attempt {attempt}/{max_retries})..."
                )
                time.sleep(delay)
            else:
                logger.error(
                    f"Request to {url} failed after {max_retries} attempts: {e}."
                )
    raise last_err
