from scout.domain.post_mortem import Loss, gap_percent, review_losses


def test_gap_is_positive_when_the_offer_was_higher() -> None:
    assert gap_percent(1_120, 1_000) == 12
    assert gap_percent(900, 1_000) == -10


def test_review_counts_reasons_and_averages_the_price_gap() -> None:
    review = review_losses(
        [
            Loss("price", 1_100, 1_000),
            Loss("price", 1_300, 1_000),
            Loss("document", None, 1_000),
            Loss("", 500, None),
        ]
    )

    assert review.lost == 4
    assert review.reasons == {"price": 2, "document": 1}
    assert review.compared == 2
    assert review.average_gap_percent == 20.0


def test_review_without_comparable_offers_has_no_average() -> None:
    review = review_losses([Loss("unknown", None, None)])

    assert review.compared == 0
    assert review.average_gap_percent is None
