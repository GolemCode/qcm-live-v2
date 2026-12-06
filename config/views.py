from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


def home(request: HttpRequest) -> HttpResponse:
    return render(request, "home.html")


@login_required
def teacher_home(request: HttpRequest) -> HttpResponse:
    return render(request, "teacher_home.html")
