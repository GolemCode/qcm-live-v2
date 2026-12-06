from django.urls import path

from live import views

urlpatterns = [
    path("enseignant/sessions/", views.session_list, name="session_list"),
    path("enseignant/sessions/lancer/", views.session_launch, name="session_launch"),
    path("enseignant/sessions/<str:code>/", views.board, name="board"),
    path("enseignant/sessions/<str:code>/etat.json", views.board_state, name="board_state"),
    path("enseignant/sessions/<str:code>/demarrer/", views.board_start, name="board_start"),
    path("enseignant/sessions/<str:code>/resultats/", views.session_results, name="results"),
    path("s/", views.join, name="join"),
    path("s/<str:code>/", views.phone, name="phone"),
    path("s/<str:code>/etudiant/<int:number>/", views.phone_confirm, name="phone_confirm"),
    path("s/<str:code>/etat.json", views.phone_state, name="phone_state"),
    path("s/<str:code>/repondre/", views.phone_answer, name="phone_answer"),
]
