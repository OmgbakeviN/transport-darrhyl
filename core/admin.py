from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Route, Ticket, Transaction, LedgerEntry


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "origin", "destination", "price_xaf", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("name", "origin", "destination")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "route", "status", "buyer", "purchased_at", "used_at", "used_by")
    list_filter = ("status", "route")
    search_fields = ("code",)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("id", "ticket", "amount_xaf", "currency", "provider", "status", "created_at", "paid_at")
    list_filter = ("status", "provider")


@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ("height", "action", "created_at", "previous_hash", "current_hash")
    list_filter = ("action",)
    search_fields = ("current_hash", "previous_hash")


admin.site.unregister(User)

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "is_staff", "is_superuser", "roles_display")
    list_filter = ("is_staff", "is_superuser", "groups")

    def roles_display(self, obj):
        return ", ".join(obj.groups.values_list("name", flat=True))
    roles_display.short_description = "Rôles"