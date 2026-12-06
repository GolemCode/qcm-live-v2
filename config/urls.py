from django.contrib.auth import views as auth_views
from django.urls import include, path

from config import views

urlpatterns = [
    path("", views.home, name="home"),
    path("connexion/", auth_views.LoginView.as_view(), name="login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    path("enseignant/", views.teacher_home, name="teacher_home"),
    path("enseignant/banque/", include("quiz.urls")),
    path("enseignant/groupes/", include("roster.urls")),
    path("", include("live.urls")),
]
