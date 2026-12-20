from datetime import datetime

from scout.adapters.persistence.sqlite_profile import SqliteProfileRepository


def test_profile_defaults_to_empty_object_and_overwrites() -> None:
    store = SqliteProfileRepository()
    assert store.get() == {}

    store.save(
        {"keywords": "pan, leche", "regions": [{"code": "13", "name": "RM"}]},
        datetime(2026, 12, 20, 10, 0),
    )
    assert store.get() == {"keywords": "pan, leche", "regions": [{"code": "13", "name": "RM"}]}

    store.save({"keywords": "aseo"}, datetime(2026, 12, 20, 11, 0))
    assert store.get() == {"keywords": "aseo"}
