from django.urls import path

from quiz import views

urlpatterns = [
    path("", views.question_list, name="question_list"),
    path("questions/nouvelle/", views.question_create, name="question_create"),
    path("questions/<int:pk>/", views.question_edit, name="question_edit"),
    path("questions/<int:pk>/supprimer/", views.question_delete, name="question_delete"),
    path("qcm/", views.quiz_list, name="quiz_list"),
    path("qcm/nouveau/", views.quiz_create, name="quiz_create"),
    path("qcm/<int:pk>/", views.quiz_detail, name="quiz_detail"),
    path("qcm/<int:pk>/modifier/", views.quiz_edit, name="quiz_edit"),
    path("qcm/<int:pk>/supprimer/", views.quiz_delete, name="quiz_delete"),
    path("qcm/<int:pk>/retirer/<int:question>/", views.quiz_remove, name="quiz_remove"),
]
