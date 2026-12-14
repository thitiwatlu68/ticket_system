from django.urls import path
from pages import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login", views.login, name="login"),
    path("front", views.front, name="front"),
    path("kitchen", views.kitchen, name="kitchen"),
    path("owner", views.owner, name="owner"),
    path("order", views.order, name="order"),
    path("t/<str:table_no>", views.table_entry, name="table-entry"),
    path("health/frontend", views.health, name="frontend-health"),
]
