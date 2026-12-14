from django.shortcuts import render

# Create your views here.
import time
from django.http import HttpResponse
def process_payment(request):
    # จํา ลองการทํา งานที่ใช้เวลานาน (เช่น สร้างรูป QR Code + ส่งอีเมลตั๋ว)
    time.sleep(2)
    return HttpResponse("<h1>Payments App</h1><p>ชํา ระเงินสํา เร็จ!สร้าง QR Code และส่งอีเมลตั๋วเรียบร้อยแล้ว</p>")