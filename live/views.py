"""Tableau (enseignant, projeté) et téléphone (étudiant).

AFF-01 : le JSON du tableau ne porte que les énoncés, celui du téléphone que les propositions.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from live.forms import LaunchForm
from live.models import FINISHED, RUNNING, WAITING, Answer, Participant, Session
from live.results import french, results
from quiz.models import NONE_OF_THESE

# AFF-03 : la forme propre à chaque couleur, 1 à 6.
SHAPES = "●▲■◆★✚"

# --- Enseignant -----------------------------------------------------------------------------


@login_required
def session_list(request: HttpRequest) -> HttpResponse:
    return render(request, "live/session_list.html", {"sessions": Session.objects.all()})


@login_required
def session_launch(request: HttpRequest) -> HttpResponse:
    form = LaunchForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return redirect("board", form.save().code)
    return render(request, "live/launch.html", {"form": form})


@login_required
def board(request: HttpRequest, code: str) -> HttpResponse:
    session = get_object_or_404(Session, code=code)
    join_url = request.build_absolute_uri("/")
    return render(request, "live/board.html", {"session": session, "join_url": join_url})


@login_required
def board_state(request: HttpRequest, code: str) -> JsonResponse:
    session = get_object_or_404(Session, code=code)
    phase = session.phase()
    data: dict = {"phase": phase}
    if phase == WAITING:
        connected = sorted(session.participants.values_list("number", flat=True))
        names = [s["name"] for n in connected if (s := session.student(n))]
        data |= {"connected": names, "total": len(session.students)}
    elif phase == RUNNING:
        slot = session.slot()
        assert slot is not None
        # DER-04 : seul décompte montré (DER-03) ; une réponse effacée (vide) ne compte pas.
        present = list(session.participants.values_list("pk", flat=True))
        given = {
            (pk, question)
            for pk, question, chosen in Answer.objects.filter(
                participant__session=session, question__in=slot.questions
            ).values_list("participant_id", "question", "choices")
            if chosen
        }
        data |= {
            "remaining": session.remaining(slot),
            "answered": sum((pk, slot.question_for(pk)) in given for pk in present),
            "present": len(present),
            "first": slot.first + 1,
            "last": slot.first + slot.size,
            "count": len(session.questions),
            "questions": [
                {
                    "color": i - slot.first + 1,
                    "shape": SHAPES[i - slot.first],
                    "text": session.questions[i]["text"],
                    "multiple": session.questions[i]["kind"] == "multiple",
                }
                for i in slot.questions
            ],
        }
    return JsonResponse(data)


@login_required
@require_POST
def board_start(request: HttpRequest, code: str) -> HttpResponse:
    Session.objects.filter(code=code, started_at__isnull=True).update(started_at=timezone.now())
    return redirect("board", code)


@login_required
def session_results(request: HttpRequest, code: str) -> HttpResponse:
    session = get_object_or_404(Session, code=code)
    context: dict = {"session": session, "finished": session.phase() == FINISHED}
    if context["finished"]:
        rows, total_max = results(session)
        context |= {
            "rows": [{**r, "note": None if r["note"] is None else french(r["note"])} for r in rows],
            "total_max": french(total_max),
        }
    return render(request, "live/results.html", context)


# --- Téléphone ------------------------------------------------------------------------------


def _participant(request: HttpRequest, session: Session) -> Participant | None:
    pk = request.session.get("live", {}).get(session.code)
    return session.participants.filter(pk=pk).first() if pk else None


def join(request: HttpRequest) -> HttpResponse:
    code = request.GET.get("code", "").strip().replace(" ", "")
    if Session.objects.filter(code=code).exists():
        return redirect("phone", code)
    return render(request, "home.html", {"error": "Session inconnue.", "code": code}, status=404)


def phone(request: HttpRequest, code: str) -> HttpResponse:
    session = Session.objects.filter(code=code).first()
    if session is None:
        return render(
            request, "home.html", {"error": "Session inconnue.", "code": code}, status=404
        )
    participant = _participant(request, session)
    if participant:
        student = session.student(participant.number)
        return render(request, "live/phone.html", {"session": session, "student": student})
    taken = set(session.participants.values_list("number", flat=True))
    students = [{**s, "taken": s["number"] in taken} for s in session.students]
    return render(request, "live/choose.html", {"session": session, "students": students})


def phone_confirm(request: HttpRequest, code: str, number: int) -> HttpResponse:
    session = get_object_or_404(Session, code=code)
    student = session.student(number)
    if student is None:
        return redirect("phone", code)
    if request.method == "POST":
        if _participant(request, session) is None:
            try:
                with transaction.atomic():
                    participant = Participant.objects.create(session=session, number=number)
            except IntegrityError:
                taken = set(session.participants.values_list("number", flat=True))
                students = [{**s, "taken": s["number"] in taken} for s in session.students]
                error = f"{student['name']} est déjà connecté sur un autre appareil."
                return render(
                    request,
                    "live/choose.html",
                    {"session": session, "students": students, "error": error},
                    status=409,
                )
            request.session["live"] = {**request.session.get("live", {}), code: participant.pk}
        return redirect("phone", code)
    return render(request, "live/confirm.html", {"session": session, "student": student})


def phone_state(request: HttpRequest, code: str) -> JsonResponse:
    session = get_object_or_404(Session, code=code)
    participant = _participant(request, session)
    if participant is None:
        return JsonResponse({"phase": "unidentified"}, status=403)
    phase = session.phase()
    data: dict = {"phase": phase}
    if phase == RUNNING:
        slot = session.slot()
        assert slot is not None
        index = slot.question_for(participant.pk)
        question = session.questions[index]
        answer = participant.answers.filter(question=index).first()
        # ETU-05 : une proposition garde son indice dans la copie figée, quelle que soit sa place.
        texts = question["choices"]
        choices = [{"id": i, "text": texts[i]["text"]} for i in participant.order(index, question)]
        if question.get("none_of_these"):
            # ETU-12 : toujours en dernier, et exclusive (attribut `none`).
            choices.append({"id": len(choices), "text": NONE_OF_THESE, "none": True})
        data |= {
            "remaining": session.remaining(slot),
            "question": index,
            "color": index - slot.first + 1,
            "shape": SHAPES[index - slot.first],
            "multiple": question["kind"] == "multiple",
            "choices": choices,
            "answer": answer.choices if answer else [],
        }
    return JsonResponse(data)


@require_POST
def phone_answer(request: HttpRequest, code: str) -> JsonResponse:
    session = get_object_or_404(Session, code=code)
    participant = _participant(request, session)
    if participant is None:
        return JsonResponse({"error": "Vous n'êtes pas identifié."}, status=403)
    try:
        body = json.loads(request.body)
        index, chosen = int(body["question"]), sorted({int(c) for c in body["choices"]})
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Réponse illisible."}, status=400)
    slot = session.slot() if session.phase() == RUNNING else None
    if slot is None or slot.question_for(participant.pk) != index:
        return JsonResponse({"error": "Temps écoulé : réponse non enregistrée."}, status=409)
    question = session.questions[index]
    count = len(question["choices"])
    none = count if question.get("none_of_these") else None  # indice de « Aucune… » (ETU-12)
    if (
        any(not 0 <= c < count and c != none for c in chosen)
        or (question["kind"] == "single" and len(chosen) > 1)
        or (none in chosen and len(chosen) > 1)
    ):
        return JsonResponse({"error": "Réponse invalide."}, status=400)
    Answer.objects.update_or_create(
        participant=participant, question=index, defaults={"choices": chosen}
    )
    return JsonResponse({"saved": True, "choices": chosen})
