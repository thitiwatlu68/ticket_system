from django.db import models

# Create your models here.
from django.db import models
from events.models import Event
class Order(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    customer_email = models.EmailField()
    quantity = models.PositiveIntegerField(default=1)
    is_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

def __str__(self):
    return f"Order #{self.id} - {self.customer_email}"