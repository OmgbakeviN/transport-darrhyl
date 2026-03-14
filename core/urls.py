from django.urls import path
from django.contrib.auth import views as auth_views
from .views import home, routes_list, buy_route, buy_success, my_tickets, register, validate_ticket, ticket_qr, ledger_list, ledger_verify, operator_dashboard

urlpatterns = [
    path("", home, name="home"),
    path("routes/", routes_list, name="routes_list"),
    path("routes/<int:route_id>/buy/", buy_route, name="buy_route"),
    path("buy/success/<str:code>/", buy_success, name="buy_success"),
    path("my-tickets/", my_tickets, name="my_tickets"),

    path("register/", register, name="register"),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("validate/", validate_ticket, name="validate_ticket"),

    path("tickets/<str:code>/qr.png", ticket_qr, name="ticket_qr"),

    path("dashboard/", operator_dashboard, name="operator_dashboard"),
    path("ledger/", ledger_list, name="ledger_list"),
    path("ledger/verify/", ledger_verify, name="ledger_verify"),

]
