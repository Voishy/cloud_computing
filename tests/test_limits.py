import threading

import pytest

from voishy.practice.limits import Limiter
from voishy.scorer.desk import Busy, Turnstile

DAY = 86_400


class Clock:
    def __init__(self):
        self.time = 10 * DAY + 100.0

    def __call__(self):
        return self.time


@pytest.fixture
def clock():
    return Clock()


def test_the_eleventh_request_in_a_minute_waits(clock):
    limiter = Limiter(10, 100, 500, clock)
    assert [limiter.take("a") for _ in range(10)] == [None] * 10
    clock.time += 20
    assert limiter.take("a") == 40
    clock.time += 40
    assert limiter.take("a") is None


def test_addresses_are_counted_apart(clock):
    limiter = Limiter(1, 100, 500, clock)
    assert limiter.take("a") is None and limiter.take("b") is None
    assert limiter.take("a") and limiter.take("b")


def test_one_home_with_many_ipv6_addresses_is_one_address(clock):
    limiter = Limiter(1, 100, 500, clock)
    assert limiter.take("2001:db8:1:2::1") is None
    assert limiter.take("2001:db8:1:2:ffff::9")
    assert limiter.take("2001:db8:1:3::1") is None


def test_ipv4_written_as_ipv6_is_still_one_address_each(clock):
    limiter = Limiter(1, 100, 500, clock)
    assert limiter.take("::ffff:1.2.3.4") is None
    assert limiter.take("::ffff:8.8.8.8") is None
    assert limiter.take("8.8.8.8")


def test_the_day_limit_lasts_until_the_next_day(clock):
    limiter = Limiter(10, 2, 500, clock)
    limiter.take("a")
    limiter.take("a")
    assert limiter.take("a") == DAY - 100
    clock.time += DAY - 100
    assert limiter.take("a") is None


def test_the_total_counts_everyone(clock):
    limiter = Limiter(10, 100, 2, clock)
    limiter.take("a")
    limiter.take("b")
    assert limiter.take("c") == DAY - 100


def test_refused_requests_are_not_counted(clock):
    limiter = Limiter(1, 100, 2, clock)
    for _ in range(5):
        limiter.take("a")
    assert limiter.take("b") is None


def test_one_runs_two_wait_and_the_fourth_is_refused():
    gate, running, most = threading.Event(), [], []
    turnstile = Turnstile(waiting=2)
    places = threading.Barrier(4)

    def work():
        with turnstile.place():
            places.wait(5)
            with turnstile.turn():
                running.append(1)
                most.append(len(running))
                gate.wait(5)
                running.pop()

    threads = [threading.Thread(target=work) for _ in range(3)]
    for thread in threads:
        thread.start()
    places.wait(5)
    with pytest.raises(Busy), turnstile.place():
        pass
    gate.set()
    for thread in threads:
        thread.join(5)
    assert most == [1, 1, 1]
    with turnstile.place():
        pass


def test_a_failed_request_frees_its_place():
    turnstile = Turnstile(waiting=0)
    for _ in range(3):
        with pytest.raises(ZeroDivisionError), turnstile.place(), turnstile.turn():
            _ = 1 / 0


def test_a_turn_given_back_can_be_used_again(clock):
    limiter = Limiter(1, 100, 500, clock)
    assert limiter.take("a") is None and limiter.take("a") == 60
    limiter.give_back("a")
    assert limiter.take("a") is None


def test_giving_back_never_helps_somebody_else(clock):
    limiter = Limiter(1, 100, 500, clock)
    limiter.take("a")
    limiter.give_back("b")
    assert limiter.take("a") == 60


def test_a_turn_from_yesterday_changes_nothing(clock):
    limiter = Limiter(1, 100, 500, clock)
    limiter.take("a")
    clock.time += DAY
    limiter.take("b")
    limiter.give_back("a")
    assert limiter.take("b") == 60


def test_a_turn_given_back_leaves_no_address_behind(clock):
    limiter = Limiter(1, 100, 500, clock)
    limiter.take("a")
    limiter.give_back("a")
    assert not limiter._accepted
