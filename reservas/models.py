from datetime import time
from django.conf import settings
from django.db import models


class PerfilUsuario(models.Model):
    ROLES = [
        ("usuario", "Usuario"),
        ("supervisor", "Supervisor"),
    ]
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    rol = models.CharField(max_length=20, choices=ROLES, default="usuario")
    telefono = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_rol_display()})"


class Cancha(models.Model):
    nombre = models.CharField(max_length=120)
    ciudad = models.CharField(max_length=80, db_index=True)
    direccion = models.CharField(max_length=200)
    telefono = models.CharField(max_length=30)
    jugadores_por_cancha = models.PositiveIntegerField(default=10)
    precio_hora = models.PositiveIntegerField()
    hora_apertura = models.TimeField(default=time(17, 0))
    hora_cierre = models.TimeField(default=time(23, 0))
    latitud = models.FloatField()
    longitud = models.FloatField()
    activa = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.nombre} ({self.ciudad})"


class Reserva(models.Model):
    ESTADOS = [
        ("reservada", "Reservada"),
        ("cancelada", "Cancelada"),
    ]
    cancha = models.ForeignKey(Cancha, on_delete=models.CASCADE, related_name="reservas")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservas",
    )
    cliente_nombre = models.CharField(max_length=120)
    cliente_telefono = models.CharField(max_length=30)
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    estado = models.CharField(max_length=15, choices=ESTADOS, default="reservada")
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cancha", "fecha", "hora_inicio"],
                condition=models.Q(estado="reservada"),
                name="reserva_activa_unica_cancha_fecha_hora",
            )
        ]

    def __str__(self):
        return f"{self.cancha.nombre} - {self.fecha} {self.hora_inicio} ({self.estado})"
