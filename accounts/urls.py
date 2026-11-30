from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import EmailLoginForm

app_name = "accounts"

urlpatterns = [
    # Your sign-up view from views.py
    path("signup/", views.signup, name="signup"),

    # Django's built-in login, using your email login form
    path("login/", auth_views.LoginView.as_view(
        template_name="accounts/login.html",
        authentication_form=EmailLoginForm,
        redirect_authenticated_user=True,
    ), name="login"),

    # Django's built-in logout
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]