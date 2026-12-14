from django.urls import path
from . import views

urlpatterns = [
    path('create/<int:event_id>/', views.create_order, name='order-create'),
    path('success/<int:order_id>/', views.order_success, name='order-success'),
]
