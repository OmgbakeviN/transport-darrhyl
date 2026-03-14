from django.db import models
from django.conf import settings
from django.utils import timezone

import json
import secrets
import hashlib

# Create your models here.

class Route(models.Model):
    name = models.CharField(max_length=120)
    origin = models.CharField(max_length=120)
    destination = models.CharField(max_length=120)
    price_xaf = models.PositiveIntegerField()
    active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.origin} → {self.destination} ({self.price_xaf} XAF)"


class TicketStatus(models.TextChoices):
    NEW = "NEW", "Nouveau"
    USED = "USED", "Utilisé"
    CANCELLED = "CANCELLED", "Annulé"


class Ticket(models.Model):
    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name="tickets")
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets_bought",
    )

    code = models.CharField(max_length=32, unique=True, db_index=True)
    status = models.CharField(max_length=12, choices=TicketStatus.choices, default=TicketStatus.NEW)

    purchased_at = models.DateTimeField(default=timezone.now)
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets_validated",
    )

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = secrets.token_hex(8).upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} - {self.route}"


class TxStatus(models.TextChoices):
    PENDING = "PENDING", "En attente"
    PAID = "PAID", "Payé"
    FAILED = "FAILED", "Échec"
    REFUNDED = "REFUNDED", "Remboursé"


class Transaction(models.Model):
    ticket = models.OneToOneField(Ticket, on_delete=models.CASCADE, related_name="transaction")
    amount_xaf = models.PositiveIntegerField()
    currency = models.CharField(max_length=8, default="XAF")

    provider = models.CharField(max_length=40, default="MANUAL")
    provider_ref = models.CharField(max_length=120, blank=True, default="")

    status = models.CharField(max_length=12, choices=TxStatus.choices, default=TxStatus.PENDING)

    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"TX {self.id} - {self.amount_xaf} {self.currency} - {self.status}"


class LedgerAction(models.TextChoices):
    TICKET_PURCHASED = "TICKET_PURCHASED", "Ticket acheté"
    TICKET_USED = "TICKET_USED", "Ticket utilisé"
    TICKET_CANCELLED = "TICKET_CANCELLED", "Ticket annulé"


class LedgerEntry(models.Model):
    height = models.PositiveIntegerField(unique=True, db_index=True)
    action = models.CharField(max_length=32, choices=LedgerAction.choices)
    payload = models.JSONField(default=dict)

    previous_hash = models.CharField(max_length=64, blank=True, default="")
    current_hash = models.CharField(max_length=64, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["height"]

    @staticmethod
    def _hash(height: int, created_at, previous_hash: str, action: str, payload: dict) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        raw = f"{height}|{created_at.isoformat()}|{previous_hash}|{action}|{canonical}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def save(self, *args, **kwargs):
        if not self.height:
            last = LedgerEntry.objects.order_by("-height").first()
            self.height = 1 if not last else last.height + 1
        if not self.previous_hash:
            last = LedgerEntry.objects.filter(height=self.height - 1).first()
            self.previous_hash = "" if not last else last.current_hash
        if not self.current_hash:
            created_at = self.created_at if self.created_at else timezone.now()
            self.current_hash = self._hash(self.height, created_at, self.previous_hash, self.action, self.payload)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"#{self.height} {self.action} {self.current_hash[:10]}…"

