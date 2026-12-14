from django.urls import path
from . import views

urlpatterns = [
    path('checkout/', views.process_payment, name='payment-checkout'),
]