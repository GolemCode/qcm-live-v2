from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from roster.forms import GroupImportForm
from roster.models import Group


@login_required
def group_list(request: HttpRequest) -> HttpResponse:
    return render(request, "roster/group_list.html", {"groups": Group.objects.all()})


@login_required
def group_import(request: HttpRequest) -> HttpResponse:
    form = GroupImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        group = form.save()
        return redirect("group_detail", group.pk)
    return render(request, "roster/group_import.html", {"form": form})


@login_required
def group_detail(request: HttpRequest, pk: int) -> HttpResponse:
    group = get_object_or_404(Group, pk=pk)
    return render(
        request, "roster/group_detail.html", {"group": group, "students": group.students.all()}
    )


@login_required
def group_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Supprime un groupe et ses étudiants après confirmation (GRP-03)."""
    group = get_object_or_404(Group, pk=pk)
    if request.method == "POST":
        group.delete()
        return redirect("group_list")
    return render(request, "roster/group_delete.html", {"group": group})
