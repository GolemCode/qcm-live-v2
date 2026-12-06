from django.urls import path

from quiz import views

urlpatterns = [
    path("", views.question_list, name="question_list"),
    path("questions/nouvelle/", views.question_create, name="question_create"),
    path("qcm/", views.quiz_list, name="quiz_list"),
    path("qcm/nouveau/", views.quiz_create, name="quiz_create"),
    path("qcm/<int:pk>/", views.quiz_detail, name="quiz_detail"),
]
