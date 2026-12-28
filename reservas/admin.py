from django.contrib import admin
from .models import Cancha, Reserva

@admin.register(Cancha)
class CanchaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "ciudad", "jugadores_por_cancha", "precio_hora", "telefono", "activa")
    list_filter = ("ciudad", "activa")
    search_fields = ("nombre", "ciudad", "direccion")

@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ("cancha", "fecha", "hora_inicio", "cliente_nombre", "cliente_telefono")
    list_filter = ("fecha", "cancha")
