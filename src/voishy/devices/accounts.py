"""What the other parts may do with a phone."""

import secrets
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from math import ceil

from django.conf import settings
from django.db import transaction
from django.db.models import F, Min
from django.utils import timezone

from voishy.devices.models import Phone
from voishy.problems import Problem


def _fingerprint(secret: str) -> str:
    # Numbers and keys are long and random, so a slow password hash would add nothing.
    return sha256(secret.encode()).hexdigest()


def _today() -> date:
    return timezone.now().date()


def known(number: str) -> bool:
    return Phone.objects.filter(number_hash=_fingerprint(number)).exists()


def register(number: str) -> tuple[Phone, str]:
    """The account of this number, made if needed, and its new key. The old key stops working."""
    key = secrets.token_urlsafe(32)
    now = {"key_hash": _fingerprint(key), "last_seen": _today()}
    phone, _ = Phone.objects.update_or_create(
        number_hash=_fingerprint(number),
        defaults=now,
        create_defaults=now | {"first_seen": _today()},
    )
    return phone, key


def find(key: str) -> Phone | None:
    """The phone with this key, which counts as a use of the app."""
    phone = Phone.objects.filter(key_hash=_fingerprint(key)).first()
    if phone and phone.last_seen != _today():
        phone.last_seen = _today()
        Phone.objects.filter(pk=phone.pk).update(last_seen=phone.last_seen)
    return phone


def forget(phone: Phone, unused_since: date | None = None) -> None:
    """Delete the account with everything that belongs to it. Only a block stays.

    With `unused_since`: not if the phone was used on that day or later."""
    with transaction.atomic():
        row = Phone.objects.select_for_update().filter(pk=phone.pk).first()
        if row is None:  # the same request twice
            return
        if unused_since and row.last_seen and row.last_seen >= unused_since:  # just came back
            return
        row.delete()
        if row.blocked:
            Phone.objects.create(number_hash=row.number_hash, blocked=True)


def forget_unused() -> None:
    """Delete the accounts that nobody used for 12 months."""
    limit = _today() - timedelta(days=365)
    for phone in Phone.objects.filter(last_seen__lt=limit):
        forget(phone, unused_since=limit)


def take_turn(phone: Phone) -> int | None:
    """Count one score. If it is not allowed: the seconds to wait, and it is not counted."""
    with transaction.atomic():
        row = Phone.objects.select_for_update().filter(pk=phone.pk).first()
        if row is None:  # deleted a moment ago
            raise Problem("device_unknown", "Make the account again.")
        now = timezone.now()
        used = row.used if row.used_on == now.date() else 0
        usual = settings.VOISHY["per_phone"]
        if used >= (usual if row.daily_limit is None else row.daily_limit):
            tomorrow = datetime.combine(now.date() + timedelta(days=1), time(), UTC)
            return ceil((tomorrow - now).total_seconds())
        row.used_on, row.used = now.date(), used + 1
        row.save(update_fields=["used_on", "used"])
        phone.used_on = row.used_on
        return None


def give_turn_back(phone: Phone) -> None:
    same_day = Phone.objects.filter(pk=phone.pk, used_on=phone.used_on, used__gt=0)
    same_day.update(used=F("used") - 1)


def hold(phone: Phone) -> bool:
    """Keep the account from being deleted until the end of this transaction. Is it still there?"""
    return Phone.objects.select_for_update().filter(pk=phone.pk).exists()


def first_day() -> date | None:
    """The day on which the first phone came."""
    return Phone.objects.aggregate(day=Min("first_seen"))["day"]


def new_on(day: date) -> int:
    return Phone.objects.filter(first_seen=day).count()
