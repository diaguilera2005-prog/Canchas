import secrets
from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from .models import Cancha, PerfilUsuario


class RegistroForm(UserCreationForm):
    nombre_completo = forms.CharField(max_length=120, required=True, label="Nombre completo")
    telefono = forms.CharField(max_length=30, required=True, label="Teléfono")
    rol = forms.ChoiceField(
        choices=[("usuario", "Usuario"), ("supervisor", "Supervisor / Administrador")],
        initial="usuario",
        label="Tipo de cuenta",
    )
    clave_supervisor = forms.CharField(
        max_length=100,
        required=False,
        label="Clave de autorización (solo Supervisor)",
        widget=forms.PasswordInput(attrs={"placeholder": "Ingresa la clave secreta si eres supervisor"}),
        help_text="Déjalo en blanco si te registras como Usuario normal.",
    )

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "nombre_completo",
            "telefono",
            "rol",
            "clave_supervisor",
            "password1",
            "password2",
        ]

    def clean_telefono(self):
        tel = self.cleaned_data["telefono"].strip()
        limpio = "".join(ch for ch in tel if ch.isdigit() or ch == "+")
        if len(limpio) < 8:
            raise forms.ValidationError("Ingresa un teléfono válido de al menos 8 dígitos.")
        return tel

    def clean(self):
        cleaned_data = super().clean()
        rol = cleaned_data.get("rol")
        clave = cleaned_data.get("clave_supervisor", "")

        if rol == "supervisor":
            clave_real = getattr(settings, "CLAVE_REGISTRO_SUPERVISOR", "")
            if not clave:
                self.add_error(
                    "clave_supervisor",
                    "Debes ingresar la clave de autorización para crear una cuenta de supervisor.",
                )
            elif not secrets.compare_digest(clave, clave_real):
                self.add_error(
                    "clave_supervisor",
                    "Clave de autorización incorrecta. No tienes permiso para crear cuenta de supervisor.",
                )
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        partes = self.cleaned_data["nombre_completo"].strip().split(" ", 1)
        user.first_name = partes[0]
        user.last_name = partes[1] if len(partes) > 1 else ""
        if commit:
            user.save()
            PerfilUsuario.objects.create(
                user=user,
                rol=self.cleaned_data["rol"],
                telefono=self.cleaned_data["telefono"],
            )
        return user


class LoginLocalForm(AuthenticationForm):
    username = forms.CharField(label="Usuario")
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput)


class CanchaForm(forms.ModelForm):
    class Meta:
        model = Cancha
        fields = [
            "nombre",
            "ciudad",
            "direccion",
            "telefono",
            "jugadores_por_cancha",
            "precio_hora",
            "hora_apertura",
            "hora_cierre",
            "latitud",
            "longitud",
            "activa",
        ]
        widgets = {
            "hora_apertura": forms.TimeInput(attrs={"type": "time"}),
            "hora_cierre": forms.TimeInput(attrs={"type": "time"}),
            "latitud": forms.NumberInput(attrs={"step": "any"}),
            "longitud": forms.NumberInput(attrs={"step": "any"}),
        }
