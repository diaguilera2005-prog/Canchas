from django.urls import path
from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("login/", views.login_view, name="login"),
    path("registro/", views.registro_view, name="registro"),
    path("logout/", views.logout_view, name="logout"),
    path("mi-cuenta/", views.panel_usuario, name="panel_usuario"),
    path("supervisor/", views.panel_supervisor, name="panel_supervisor"),
    path("cancha/<int:cancha_id>/agendar/", views.agendar_cancha, name="agendar_cancha"),
]
