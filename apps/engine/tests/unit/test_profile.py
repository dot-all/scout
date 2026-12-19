from scout.domain.profile import Profile


def test_empty_profile_has_no_restrictions() -> None:
    profile = Profile()

    assert profile.keywords == ()
    assert profile.regions == ()
    assert profile.segments == ()
    assert profile.min_amount is None
    assert profile.max_amount is None
    assert profile.exclude_keywords == ()
