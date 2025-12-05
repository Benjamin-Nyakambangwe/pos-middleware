from django.db import models


class PosState(models.Model):
    """
    Singleton-style table to persist STAN/RRN counters.
    """

    stan = models.PositiveIntegerField(default=100000)
    rrn = models.PositiveIntegerField(default=100000)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"PosState(stan={self.stan}, rrn={self.rrn})"


class TransactionJournal(models.Model):
    """
    Minimal transaction journal for audit/reconciliation.
    """

    stan = models.PositiveIntegerField()
    rrn = models.PositiveIntegerField()
    txn_type = models.CharField(max_length=32)
    amount_minor = models.BigIntegerField(null=True, blank=True)
    currency_code = models.CharField(max_length=3, default="840")
    response_code = models.CharField(max_length=4, blank=True)
    message_reason_code = models.CharField(max_length=4, blank=True)
    reversal = models.BooleanField(default=False)
    raw_request = models.TextField(blank=True)
    raw_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"Txn {self.txn_type} stan={self.stan} rrn={self.rrn}"
