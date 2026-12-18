from scout.adapters.sources.mercado_publico.throttle import Throttle


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_first_call_does_not_wait() -> None:
    fake = FakeTime()
    Throttle(2.0, fake.clock, fake.sleep).wait()

    assert fake.slept == []


def test_second_call_waits_for_the_remaining_interval() -> None:
    fake = FakeTime()
    throttle = Throttle(2.0, fake.clock, fake.sleep)
    throttle.wait()
    fake.now = 0.5
    throttle.wait()

    assert fake.slept == [1.5]


def test_call_after_the_interval_does_not_wait() -> None:
    fake = FakeTime()
    throttle = Throttle(2.0, fake.clock, fake.sleep)
    throttle.wait()
    fake.now = 5.0
    throttle.wait()

    assert fake.slept == []
