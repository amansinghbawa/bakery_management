"""Helpers for PostgreSQL concurrency tests: run work in threads with their own connections."""

import threading

from django.db import connection, transaction

from catalog.models import BakeryItem

WAIT = 10  # seconds; a test that waits this long has deadlocked or hung


class InThread(threading.Thread):
    """Runs fn() in a thread with its own database connection; keeps its result or exception."""

    def __init__(self, fn):
        super().__init__(daemon=True)
        self.fn = fn
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.fn()
        except Exception as exc:  # noqa: BLE001 - the test reports it
            self.error = exc
        finally:
            connection.close()

    def outcome(self):
        self.join(WAIT)
        if self.is_alive():
            raise AssertionError("thread did not finish: deadlock or hang")
        if self.error is not None:
            raise self.error
        return self.result


class ItemLockHolder(threading.Thread):
    """Holds an item's row lock, as an order or restock in progress does, until release().

    If stock is given, it is written under the lock and committed on release.
    """

    def __init__(self, pk, stock=None):
        super().__init__(daemon=True)
        self.pk = pk
        self.stock = stock
        self.locked = threading.Event()
        self._release = threading.Event()

    def run(self):
        try:
            with transaction.atomic():
                BakeryItem.objects.select_for_update().get(pk=self.pk)
                if self.stock is not None:
                    BakeryItem.objects.filter(pk=self.pk).update(stock_quantity=self.stock)
                self.locked.set()
                self._release.wait(WAIT)
        finally:
            connection.close()

    def __enter__(self):
        self.start()
        if not self.locked.wait(WAIT):
            raise AssertionError("could not take the item lock")
        return self

    def __exit__(self, *exc):
        self._release.set()
        self.join(WAIT)
