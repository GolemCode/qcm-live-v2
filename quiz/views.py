from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from quiz.forms import QuestionForm, QuizForm
from quiz.models import Question, Quiz


@login_required
def question_list(request: HttpRequest) -> HttpResponse:
    questions = Question.objects.prefetch_related("choices")
    return render(request, "quiz/question_list.html", {"questions": questions})


@login_required
def question_create(request: HttpRequest) -> HttpResponse:
    form = QuestionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("question_list")
    return render(request, "quiz/question_form.html", {"form": form})


@login_required
def question_edit(request: HttpRequest, pk: int) -> HttpResponse:
    question = get_object_or_404(Question, pk=pk)
    form = QuestionForm(request.POST or None, instance=question)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("question_list")
    return render(request, "quiz/question_form.html", {"form": form, "editing": True})


@login_required
def question_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Supprime une question après confirmation ; elle quitte ses QCM (BAN-07)."""
    question = get_object_or_404(Question, pk=pk)
    if request.method == "POST":
        question.delete()
        return redirect("question_list")
    quizzes = Quiz.by_title(Quiz.objects.filter(items__question=question))
    return render(request, "quiz/question_delete.html", {"question": question, "quizzes": quizzes})


@login_required
def quiz_list(request: HttpRequest) -> HttpResponse:
    return render(request, "quiz/quiz_list.html", {"quizzes": Quiz.by_title(Quiz.objects.all())})


@login_required
def quiz_create(request: HttpRequest) -> HttpResponse:
    form = QuizForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        quiz = form.save()
        return redirect("quiz_detail", quiz.pk)
    return render(request, "quiz/quiz_form.html", {"form": form})


@login_required
def quiz_edit(request: HttpRequest, pk: int) -> HttpResponse:
    quiz = get_object_or_404(Quiz, pk=pk)
    form = QuizForm(request.POST or None, instance=quiz)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("quiz_detail", quiz.pk)
    return render(request, "quiz/quiz_form.html", {"form": form, "editing": True})


@login_required
def quiz_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Supprime un QCM après confirmation ; ses questions restent dans la banque (BAN-08)."""
    quiz = get_object_or_404(Quiz, pk=pk)
    if request.method == "POST":
        quiz.delete()
        return redirect("quiz_list")
    return render(request, "quiz/quiz_delete.html", {"quiz": quiz})


@login_required
@require_POST
def quiz_remove(request: HttpRequest, pk: int, question: int) -> HttpResponse:
    """Retire une question de ce seul QCM ; elle reste dans la banque (CMP-05)."""
    quiz = get_object_or_404(Quiz, pk=pk)
    quiz.items.filter(question_id=question).delete()
    return redirect("quiz_detail", quiz.pk)


@login_required
def quiz_detail(request: HttpRequest, pk: int) -> HttpResponse:
    quiz = get_object_or_404(Quiz, pk=pk)
    return render(
        request, "quiz/quiz_detail.html", {"quiz": quiz, "questions": quiz.ordered_questions()}
    )
