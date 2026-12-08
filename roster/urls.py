from django.urls import path

from roster import views

urlpatterns = [
    path("", views.group_list, name="group_list"),
    path("importer/", views.group_import, name="group_import"),
    path("<int:pk>/", views.group_detail, name="group_detail"),
    path("<int:pk>/supprimer/", views.group_delete, name="group_delete"),
]
