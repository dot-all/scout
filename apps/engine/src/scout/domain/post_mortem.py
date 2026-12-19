from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Loss:
    reason: str
    my_offer: float | None
    winning_amount: float | None


@dataclass(frozen=True)
class LossReview:
    lost: int
    reasons: dict[str, int]
    compared: int
    average_gap_percent: float | None


def gap_percent(my_offer: float, winning_amount: float) -> float:
    """How much higher (positive) or lower (negative) the offer was than the winning one."""
    return (my_offer - winning_amount) / winning_amount * 100


def review_losses(losses: list[Loss]) -> LossReview:
    reasons = Counter(loss.reason for loss in losses if loss.reason)
    gaps = [
        gap_percent(loss.my_offer, loss.winning_amount)
        for loss in losses
        if loss.my_offer is not None and loss.winning_amount
    ]
    average = round(sum(gaps) / len(gaps), 1) if gaps else None
    return LossReview(len(losses), dict(reasons), len(gaps), average)
