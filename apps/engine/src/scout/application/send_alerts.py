from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.matching import Match
from scout.domain.profile import Profile
from scout.ports.alert_log import AlertLog
from scout.ports.notifier import Notifier

DEFAULT_MAX_ITEMS = 25


@dataclass(frozen=True)
class AlertResult:
    matched: int
    new: int
    batch: tuple[Match, ...]
    sent: bool


class SendAlerts:
    def __init__(
        self,
        finder: FindMatchingTenders,
        log: AlertLog,
        notifier: Notifier,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._finder = finder
        self._log = log
        self._notifier = notifier
        self._now = now

    def run(
        self,
        recipient: str,
        profile: Profile,
        max_items: int = DEFAULT_MAX_ITEMS,
        dry_run: bool = False,
    ) -> AlertResult:
        moment = self._now()
        matches = self._finder.run(profile, open_at=moment)
        already_sent = self._log.sent_codes(recipient)
        new = [found for found in matches if found.tender.code not in already_sent]
        batch = tuple(new[:max_items])
        sent = bool(batch) and not dry_run
        if sent:
            self._notifier.notify(recipient, batch)
            self._log.mark_sent(recipient, [found.tender.code for found in batch], moment)
        return AlertResult(matched=len(matches), new=len(new), batch=batch, sent=sent)
