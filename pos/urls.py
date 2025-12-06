from django.urls import path

from pos import views

urlpatterns = [
    path("session/init/", views.session_init),
    path("session/close/", views.session_close),
    path("transaction/purchase/", views.purchase),
    path("transaction/deposit/", views.deposit),
    path("transaction/refund/", views.refund),
    path("transaction/reversal/", views.reversal),
    path("transaction/confirm/", views.confirm),
    path("inquiry/balance/", views.balance),
    path("inquiry/status/", views.status),
]

