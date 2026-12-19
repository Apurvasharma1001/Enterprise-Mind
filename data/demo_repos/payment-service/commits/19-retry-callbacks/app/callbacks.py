import logging
import time

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import payments
from app.schemas import ProviderCallback

logger = logging.getLogger(__name__)

# CardPay gives up after its own third try, so a short database outage loses the capture
# unless the service retries too.
CAPTURE_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 0.5


def apply_callback(session: Session, callback: ProviderCallback) -> None:
    for attempt in range(1, CAPTURE_ATTEMPTS + 1):
        try:
            payments.mark_captured(session, callback.payment_id)
            return
        except OperationalError:
            session.rollback()
            if attempt == CAPTURE_ATTEMPTS:
                raise
            logger.warning(
                "capture of payment %s failed, attempt %d of %d",
                callback.payment_id,
                attempt,
                CAPTURE_ATTEMPTS,
            )
            time.sleep(RETRY_WAIT_SECONDS * attempt)
