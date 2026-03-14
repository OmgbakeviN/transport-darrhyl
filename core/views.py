import qrcode

from io import BytesIO

from django.db.models import Sum
from django.core.paginator import Paginator
from django.contrib.auth import login
from django.contrib.auth.models import Group
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from django.http import HttpResponse, HttpResponseForbidden
from django.urls import reverse

from .forms import RegisterForm
from .permissions import (
    group_required,
    ROLE_PASSENGER,
    ROLE_CONTROLLER,
    ROLE_ADMIN,
)
from .models import Route, Ticket, Transaction, TxStatus, LedgerEntry, LedgerAction, TicketStatus


def home(request):
    return render(request, "core/home.html")


def routes_list(request):
    routes = Route.objects.filter(active=True).order_by("origin", "destination")
    return render(request, "core/routes_list.html", {"routes": routes})


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()

            passenger_group, _ = Group.objects.get_or_create(name=ROLE_PASSENGER)
            user.groups.add(passenger_group)

            login(request, user)
            return redirect("routes_list")
    else:
        form = RegisterForm()

    return render(request, "registration/register.html", {"form": form})


@login_required
def buy_route(request, route_id: int):
    route = get_object_or_404(Route, id=route_id, active=True)

    if request.method == "POST":
        buyer = request.user

        ticket = Ticket.objects.create(route=route, buyer=buyer)

        tx = Transaction.objects.create(
            ticket=ticket,
            amount_xaf=route.price_xaf,
            status=TxStatus.PAID,
            paid_at=timezone.now(),
            provider="MANUAL",
        )

        LedgerEntry.objects.create(
            action=LedgerAction.TICKET_PURCHASED,
            payload={
                "ticket_id": ticket.id,
                "ticket_code": ticket.code,
                "route_id": route.id,
                "amount_xaf": route.price_xaf,
                "buyer_id": buyer.id,
                "transaction_id": tx.id,
                "timestamp": timezone.now().isoformat(),
            },
        )

        return redirect("buy_success", code=ticket.code)

    return render(request, "core/buy_confirm.html", {"route": route})


@login_required
def buy_success(request, code: str):
    ticket = get_object_or_404(Ticket, code=code, buyer=request.user)
    return render(request, "core/buy_success.html", {"ticket": ticket})


@login_required
def my_tickets(request):
    tickets = Ticket.objects.filter(buyer=request.user).order_by("-purchased_at")
    return render(request, "core/my_tickets.html", {"tickets": tickets})


@group_required(ROLE_CONTROLLER)
def validate_ticket(request):
    result = None
    initial_code = (request.GET.get("code") or "").strip().upper()

    if request.method == "POST":
        code = (request.POST.get("code") or "").strip().upper()
        ticket = Ticket.objects.filter(code=code).select_related("route", "buyer").first()

        if not ticket:
            result = {"ok": False, "message": "Ticket introuvable."}
        elif ticket.status == TicketStatus.USED:
            result = {"ok": False, "message": "Ticket déjà utilisé.", "ticket": ticket}
        elif ticket.status == TicketStatus.CANCELLED:
            result = {"ok": False, "message": "Ticket annulé.", "ticket": ticket}
        else:
            ticket.status = TicketStatus.USED
            ticket.used_at = timezone.now()
            ticket.used_by = request.user
            ticket.save()

            LedgerEntry.objects.create(
                action=LedgerAction.TICKET_USED,
                payload={
                    "ticket_id": ticket.id,
                    "ticket_code": ticket.code,
                    "route_id": ticket.route_id,
                    "validator_id": request.user.id,
                    "timestamp": timezone.now().isoformat(),
                },
            )

            result = {"ok": True, "message": "Ticket validé avec succès.", "ticket": ticket}

        initial_code = code

    return render(request, "core/validate_ticket.html", {"result": result, "initial_code": initial_code})

@login_required
def ticket_qr(request, code: str):
    ticket = Ticket.objects.select_related("buyer").filter(code=code).first()
    if not ticket:
        return HttpResponse(status=404)

    is_buyer = ticket.buyer_id == request.user.id
    is_controller = request.user.is_superuser or request.user.groups.filter(name="CONTROLLER").exists()

    if not (is_buyer or is_controller):
        return HttpResponseForbidden("Forbidden")

    target_url = request.build_absolute_uri(reverse("validate_ticket") + f"?code={ticket.code}")

    img = qrcode.make(target_url)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")

@group_required(ROLE_ADMIN)
def operator_dashboard(request):
    total_tickets = Ticket.objects.count()
    used_tickets = Ticket.objects.filter(status=TicketStatus.USED).count()
    new_tickets = Ticket.objects.filter(status=TicketStatus.NEW).count()

    revenue = Transaction.objects.filter(status=TxStatus.PAID).aggregate(s=Sum("amount_xaf"))["s"] or 0
    tx_count = Transaction.objects.count()

    last_txs = (
        Transaction.objects.select_related("ticket", "ticket__route")
        .order_by("-created_at")[:10]
    )

    ledger_height = LedgerEntry.objects.count()
    last_block = LedgerEntry.objects.order_by("-height").first()

    context = {
        "total_tickets": total_tickets,
        "used_tickets": used_tickets,
        "new_tickets": new_tickets,
        "revenue": revenue,
        "tx_count": tx_count,
        "last_txs": last_txs,
        "ledger_height": ledger_height,
        "last_block": last_block,
    }
    return render(request, "core/operator_dashboard.html", context)


@group_required(ROLE_ADMIN)
def ledger_list(request):
    qs = LedgerEntry.objects.order_by("-height")
    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "core/ledger_list.html", {"page": page})


def _verify_ledger_chain():
    entries = LedgerEntry.objects.order_by("height")
    prev_hash = ""
    issues = []
    for e in entries:
        expected_prev = prev_hash
        expected_hash = LedgerEntry._hash(e.height, e.created_at, expected_prev, e.action, e.payload)

        ok_prev = (e.previous_hash == expected_prev)
        ok_hash = (e.current_hash == expected_hash)

        if not ok_prev or not ok_hash:
            issues.append({
                "height": e.height,
                "ok_prev": ok_prev,
                "ok_hash": ok_hash,
                "expected_prev": expected_prev,
                "stored_prev": e.previous_hash,
                "expected_hash": expected_hash,
                "stored_hash": e.current_hash,
            })

        prev_hash = e.current_hash

    return {"ok": len(issues) == 0, "issues": issues, "count": entries.count()}


@group_required(ROLE_ADMIN)
def ledger_verify(request):
    result = _verify_ledger_chain()
    return render(request, "core/ledger_verify.html", {"result": result})

