from datetime import datetime, time, timedelta
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .forms import CanchaForm, LoginLocalForm, RegistroForm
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


def generar_bloques_cancha(cancha):
    bloques = []
    actual = datetime.combine(datetime.today(), cancha.hora_apertura or time(17, 0))
    fin = datetime.combine(datetime.today(), cancha.hora_cierre or time(23, 0))
    if fin <= actual:
        fin += timedelta(days=1)
    while actual < fin:
        bloques.append(actual.strftime("%H:%M"))
        actual += timedelta(hours=1)
    return bloques or HORARIOS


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
        bloques = generar_bloques_cancha(c)
        ocupadas_hoy = Reserva.objects.filter(cancha=c, fecha=hoy, estado="reservada").count()
        libres_hoy = max(len(bloques) - ocupadas_hoy, 0)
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
    ciudad_filtro = request.GET.get("ciudad", "").strip()
    cancha_id = request.GET.get("cancha", "").strip()
    estado_filtro = request.GET.get("estado", "todos").strip()

    form_cancha = CanchaForm(initial={
        "ciudad": ciudad_filtro or "Los Ángeles",
        "hora_apertura": "17:00",
        "hora_cierre": "23:00",
        "latitud": -37.4689,
        "longitud": -72.3527,
        "activa": True,
    })

    if request.method == "POST":
        accion = request.POST.get("accion")

        if accion == "crear_cancha":
            form_cancha = CanchaForm(request.POST)
            if form_cancha.is_valid():
                cancha_nueva = form_cancha.save()
                messages.success(request, f"Cancha '{cancha_nueva.nombre}' agregada.")
                return redirect(
                    f"/supervisor/?fecha={fecha_str}&ciudad={cancha_nueva.ciudad}&cancha={cancha_nueva.id}&estado={estado_filtro}"
                )
            messages.error(request, "Revisa los campos del formulario para agregar la cancha.")
        else:
            reserva_id = request.POST.get("reserva_id")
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
            return redirect(
                f"/supervisor/?fecha={fecha_str}&ciudad={ciudad_filtro}&cancha={cancha_id}&estado={estado_filtro}"
            )

    todas_canchas = Cancha.objects.all().order_by("nombre")
    canchas_filtradas = todas_canchas
    if ciudad_filtro:
        canchas_filtradas = canchas_filtradas.filter(ciudad__icontains=ciudad_filtro)
    if cancha_id.isdigit():
        canchas_filtradas = canchas_filtradas.filter(id=int(cancha_id))

    reservas_qs = Reserva.objects.filter(fecha=fecha_str, cancha__in=canchas_filtradas).select_related("cancha", "usuario")
    reservas_map = {
        (r.cancha_id, r.hora_inicio.strftime("%H:%M")): r
        for r in reservas_qs.filter(estado="reservada")
    }

    filas = []
    canchas_json = []
    for c in canchas_filtradas:
        bloques = []
        for h in generar_bloques_cancha(c):
            res_activa = reservas_map.get((c.id, h))
            es_ocupado = res_activa is not None
            if estado_filtro == "ocupado" and not es_ocupado:
                continue
            if estado_filtro == "libre" and es_ocupado:
                continue
            bloques.append({"hora": h, "reserva": res_activa})

        if estado_filtro in ("ocupado", "libre") and not bloques:
            continue

        filas.append({"cancha": c, "bloques": bloques})
        canchas_json.append({
            "id": c.id,
            "nombre": c.nombre,
            "ciudad": c.ciudad,
            "direccion": c.direccion,
            "precio": fmt_clp(c.precio_hora),
            "lat": c.latitud,
            "lng": c.longitud,
        })

    historial_canceladas = reservas_qs.filter(estado="cancelada").order_by("-hora_inicio")

    return render(
        request,
        "reservas/panel_supervisor.html",
        {
            "fecha": fecha_str,
            "ciudad_filtro": ciudad_filtro,
            "canchas": todas_canchas,
            "cancha_seleccionada": cancha_id,
            "estado_filtro": estado_filtro,
            "form_cancha": form_cancha,
            "filas": filas,
            "canchas_json": canchas_json,
            "historial_canceladas": historial_canceladas,
        },
    )


def agendar_cancha(request, cancha_id):
    cancha = get_object_or_404(Cancha, id=cancha_id, activa=True)
    cancha.precio_clp = fmt_clp(cancha.precio_hora)
    horarios_cancha = generar_bloques_cancha(cancha)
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
            "horarios": horarios_cancha,
            "horas_ocupadas": horas_ocupadas_txt,
            "nombre_inicial": nombre_inicial,
            "telefono_inicial": telefono_inicial,
            "error": error,
            "ok": ok,
        },
    )
