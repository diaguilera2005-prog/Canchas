from datetime import datetime
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .forms import LoginLocalForm, RegistroForm
from .models import Cancha, PerfilUsuario, Reserva

HORARIOS = ["17:00", "18:00", "19:00", "20:00", "21:00", "22:00"]

def fmt_clp(valor):
    return f"${valor:,.0f}".replace(",", ".")

def obtener_rol(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return "supervisor"
    perfil, _ = PerfilUsuario.objects.get_or_create(user=user)
    return perfil.rol

def registro_view(request):
    if request.user.is_authenticated:
        return redirect("panel_supervisor" if obtener_rol(request.user) == "supervisor" else "panel_usuario")

    if request.method == "POST":
        form = RegistroForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Cuenta creada correctamente.")
            return redirect("panel_supervisor" if obtener_rol(user) == "supervisor" else "panel_usuario")
    else:
        form = RegistroForm()
    return render(request, "reservas/registro.html", {"form": form})

def login_view(request):
    if request.user.is_authenticated:
        return redirect("panel_supervisor" if obtener_rol(request.user) == "supervisor" else "panel_usuario")

    if request.method == "POST":
        form = LoginLocalForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            destino = request.GET.get("next") or (
                "panel_supervisor" if obtener_rol(user) == "supervisor" else "panel_usuario"
            )
            return redirect(destino)
    else:
        form = LoginLocalForm(request)
    return render(request, "reservas/login.html", {"form": form})

def logout_view(request):
    logout(request)
    return redirect("inicio")

def inicio(request):
    ciudad = request.GET.get("ciudad", "").strip()
    hoy = timezone.localdate().isoformat()
    canchas_qs = Cancha.objects.filter(activa=True)
    if ciudad:
        canchas_qs = canchas_qs.filter(ciudad__icontains=ciudad)

    canchas_lista = []
    canchas_data = []
    for c in canchas_qs:
        ocupadas_hoy = Reserva.objects.filter(cancha=c, fecha=hoy, estado="reservada").count()
        libres_hoy = max(len(HORARIOS) - ocupadas_hoy, 0)
        c.precio_clp = fmt_clp(c.precio_hora)
        c.libres_hoy = libres_hoy
        canchas_lista.append(c)
        canchas_data.append({
            "id": c.id,
            "nombre": c.nombre,
            "ciudad": c.ciudad,
            "direccion": c.direccion,
            "telefono": c.telefono,
            "jugadores": c.jugadores_por_cancha,
            "precio": c.precio_clp,
            "libres_hoy": libres_hoy,
            "lat": c.latitud,
            "lng": c.longitud,
        })

    return render(
        request,
        "reservas/inicio.html",
        {
            "canchas": canchas_lista,
            "canchas_json": canchas_data,
            "ciudad": ciudad,
            "rol_actual": obtener_rol(request.user),
        },
    )

@login_required
def panel_usuario(request):
    if obtener_rol(request.user) == "supervisor":
        return redirect("panel_supervisor")

    historial = (
        Reserva.objects.filter(usuario=request.user)
        .select_related("cancha")
        .order_by("-fecha", "-hora_inicio")
    )
    for r in historial:
        r.precio_clp = fmt_clp(r.cancha.precio_hora)

    canchas = Cancha.objects.filter(activa=True)
    perfil = getattr(request.user, "perfil", None)
    return render(
        request,
        "reservas/panel_usuario.html",
        {"historial": historial, "canchas": canchas, "perfil": perfil},
    )

@login_required
def panel_supervisor(request):
    if obtener_rol(request.user) != "supervisor":
        messages.error(request, "No tienes permisos de supervisor.")
        return redirect("panel_usuario")

    fecha_str = request.GET.get("fecha") or timezone.localdate().isoformat()
    cancha_id = request.GET.get("cancha", "")

    if request.method == "POST":
        reserva_id = request.POST.get("reserva_id")
        accion = request.POST.get("accion")
        reserva = get_object_or_404(Reserva, id=reserva_id)
        if accion == "liberar":
            reserva.estado = "cancelada"
            reserva.save(update_fields=["estado"])
            messages.success(request, f"Hora {reserva.hora_inicio.strftime('%H:%M')} marcada como disponible.")
        elif accion == "reabrir":
            existe = Reserva.objects.filter(
                cancha=reserva.cancha,
                fecha=reserva.fecha,
                hora_inicio=reserva.hora_inicio,
                estado="reservada",
            ).exclude(id=reserva.id).exists()
            if existe:
                messages.error(request, "Ya existe otra reserva activa en ese horario.")
            else:
                reserva.estado = "reservada"
                reserva.save(update_fields=["estado"])
                messages.success(request, "Reserva reactivada.")
        return redirect(f"/supervisor/?fecha={fecha_str}&cancha={cancha_id}")

    canchas = Cancha.objects.filter(activa=True)
    reservas_qs = Reserva.objects.filter(fecha=fecha_str).select_related("cancha", "usuario")
    if cancha_id.isdigit():
        reservas_qs = reservas_qs.filter(cancha_id=int(cancha_id))

    reservas_map = {
        (r.cancha_id, r.hora_inicio.strftime("%H:%M")): r
        for r in reservas_qs.filter(estado="reservada")
    }

    filas = []
    for c in canchas:
        if cancha_id.isdigit() and c.id != int(cancha_id):
            continue
        bloques = []
        for h in HORARIOS:
            res_activa = reservas_map.get((c.id, h))
            bloques.append({"hora": h, "reserva": res_activa})
        filas.append({"cancha": c, "bloques": bloques})

    historial_canceladas = reservas_qs.filter(estado="cancelada").order_by("-hora_inicio")
    return render(
        request,
        "reservas/panel_supervisor.html",
        {
            "fecha": fecha_str,
            "canchas": canchas,
            "cancha_seleccionada": cancha_id,
            "filas": filas,
            "historial_canceladas": historial_canceladas,
        },
    )

def agendar_cancha(request, cancha_id):
    cancha = get_object_or_404(Cancha, id=cancha_id, activa=True)
    cancha.precio_clp = fmt_clp(cancha.precio_hora)
    fecha_str = request.GET.get("fecha") or timezone.localdate().isoformat()
    error = None
    ok = False

    perfil = getattr(request.user, "perfil", None) if request.user.is_authenticated else None
    nombre_inicial = (
        f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
        if request.user.is_authenticated else ""
    )
    telefono_inicial = perfil.telefono if perfil else ""

    if request.method == "POST":
        fecha_str = request.POST["fecha"]
        hora_str = request.POST["hora_inicio"]
        hora_obj = datetime.strptime(hora_str, "%H:%M").time()
        try:
            Reserva.objects.create(
                cancha=cancha,
                usuario=request.user if request.user.is_authenticated else None,
                cliente_nombre=request.POST["cliente_nombre"].strip(),
                cliente_telefono=request.POST["cliente_telefono"].strip(),
                fecha=fecha_str,
                hora_inicio=hora_obj,
                estado="reservada",
            )
            ok = True
        except IntegrityError:
            error = "Ese bloque horario ya está reservado para esta cancha."

    ocupadas = set(
        Reserva.objects.filter(cancha=cancha, fecha=fecha_str, estado="reservada")
        .values_list("hora_inicio", flat=True)
    )
    horas_ocupadas_txt = {h.strftime("%H:%M") for h in ocupadas}

    return render(
        request,
        "reservas/agendar.html",
        {
            "cancha": cancha,
            "fecha": fecha_str,
            "horarios": HORARIOS,
            "horas_ocupadas": horas_ocupadas_txt,
            "nombre_inicial": nombre_inicial,
            "telefono_inicial": telefono_inicial,
            "error": error,
            "ok": ok,
        },
    )
