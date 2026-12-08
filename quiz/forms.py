from __future__ import annotations

from django import forms
from django.db import transaction

from quiz.models import NONE_OF_THESE, Choice, Question, Quiz, QuizItem
from quiz.scoring import ScoringError, parse_scoring

MAX_CHOICES = 8


def instance_initial(question: Question) -> dict:
    """Valeurs du formulaire pour une question enregistrée (BAN-05)."""
    initial: dict[str, object] = {
        "kind": question.kind,
        "text": question.text,
        "scoring": question.scoring,
        "none_of_these": question.none_of_these,
        "ordered": question.ordered,
    }
    for i, choice in enumerate(question.choices.all(), 1):
        initial[f"choice_{i}"] = choice.text
        initial[f"correct_{i}"] = choice.correct
        initial[f"points_{i}"] = choice.points
    return initial


class QuestionForm(forms.Form):
    kind = forms.ChoiceField(label="Type", choices=Question.KINDS, widget=forms.RadioSelect)
    text = forms.CharField(label="Énoncé", widget=forms.Textarea(attrs={"rows": 3}))
    scoring = forms.CharField(
        label="Barème (AMC)",
        required=False,
        max_length=200,
        help_text="Par exemple b=2,m=-0.5 ; vide : b=1, m=0, v=0.",
    )
    none_of_these = forms.BooleanField(
        label=f"Proposer « {NONE_OF_THESE} »",
        required=False,
        help_text="Question multiple : en dernier, juste si aucune autre ne l'est.",
    )
    ordered = forms.BooleanField(
        label="Ne pas mélanger les propositions",
        required=False,
        help_text="Les téléphones les montrent dans l'ordre ci-dessus.",
    )

    def __init__(self, *args, instance: Question | None = None, **kwargs) -> None:
        self.instance = instance
        if instance is not None:
            kwargs["initial"] = instance_initial(instance)
        super().__init__(*args, **kwargs)
        for i in range(1, MAX_CHOICES + 1):
            self.fields[f"choice_{i}"] = forms.CharField(
                label=f"Proposition {i}", required=False, max_length=200
            )
            self.fields[f"correct_{i}"] = forms.BooleanField(label=f"Juste {i}", required=False)
            self.fields[f"points_{i}"] = forms.DecimalField(
                label=f"Points {i}", required=False, max_digits=9, decimal_places=3
            )

    def rows(self) -> list[tuple[forms.BoundField, forms.BoundField, forms.BoundField]]:
        return [
            (self[f"choice_{i}"], self[f"correct_{i}"], self[f"points_{i}"])
            for i in range(1, MAX_CHOICES + 1)
        ]

    def clean_scoring(self) -> str:
        value = self.cleaned_data["scoring"].strip()
        try:
            parse_scoring(value)
        except ScoringError as error:
            raise forms.ValidationError(str(error)) from error
        return value

    def clean(self) -> dict:
        data = super().clean() or {}
        filled = [
            (
                data.get(f"choice_{i}", "").strip(),
                data.get(f"correct_{i}", False),
                data.get(f"points_{i}"),
            )
            for i in range(1, MAX_CHOICES + 1)
        ]
        filled = [row for row in filled if row[0]]
        if len(filled) < 2:
            raise forms.ValidationError("Il faut de 2 à 8 propositions.")
        right = sum(1 for _, ok, _ in filled if ok)
        if data.get("kind") == Question.SINGLE and right != 1:
            raise forms.ValidationError("Une question simple a exactement une proposition juste.")
        none = data.get("none_of_these", False)
        if none and data.get("kind") != Question.MULTIPLE:
            raise forms.ValidationError(f"Seule une question multiple propose « {NONE_OF_THESE} ».")
        if data.get("kind") == Question.MULTIPLE:
            if right < 1 and not none:
                raise forms.ValidationError(
                    "Une question multiple a au moins une proposition juste."
                )
            if any(points is not None for _, _, points in filled):
                raise forms.ValidationError(
                    "Seule une question simple donne des points à une proposition."
                )
        data["filled"] = filled
        return data

    @transaction.atomic
    def save(self) -> Question:
        data = self.cleaned_data
        fields = {
            "kind": data["kind"],
            "text": data["text"].strip(),
            "scoring": data["scoring"],
            "none_of_these": data["none_of_these"],
            "ordered": data["ordered"],
        }
        if self.instance is None:
            question = Question.objects.create(**fields)
        else:
            # Modification sur place (BAN-05) : les sessions gardent leur copie figée.
            question = self.instance
            for name, value in fields.items():
                setattr(question, name, value)
            question.save()
            question.choices.all().delete()
        Choice.objects.bulk_create(
            Choice(question=question, position=i, text=text, correct=ok, points=points)
            for i, (text, ok, points) in enumerate(data["filled"])
        )
        return question


class QuizForm(forms.Form):
    title = forms.CharField(label="Titre", max_length=200)
    questions = forms.ModelMultipleChoiceField(
        label="Questions",
        queryset=Question.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Cochez au moins une question."},
    )

    def __init__(self, *args, instance: Quiz | None = None, **kwargs) -> None:
        self.instance = instance
        if instance is not None:
            # Modification (BAN-06) : le titre et les questions cochées du QCM.
            kwargs["initial"] = {"title": instance.title, "questions": instance.questions.all()}
        super().__init__(*args, **kwargs)

    @transaction.atomic
    def save(self) -> Quiz:
        title = self.cleaned_data["title"].strip()
        kept: list[int] = []
        if self.instance is None:
            quiz = Quiz.objects.create(title=title)
        else:
            quiz = self.instance
            quiz.title = title
            quiz.save()
            kept = [q.pk for q in quiz.ordered_questions()]
            quiz.items.all().delete()
        # CMP-04 : les questions gardées restent dans leur ordre, puis les ajouts
        # dans l'ordre de la banque (ordre de création) ; à la création, ce dernier seul.
        bank = sorted(self.cleaned_data["questions"], key=lambda q: (q.created_at, q.pk))
        chosen = [q for pk in kept for q in bank if q.pk == pk]
        chosen += [q for q in bank if q.pk not in kept]
        QuizItem.objects.bulk_create(
            QuizItem(quiz=quiz, question=q, position=i) for i, q in enumerate(chosen)
        )
        return quiz
