from django import forms

from live.models import Session
from quiz.models import Quiz
from roster.models import Group


class LaunchForm(forms.Form):
    quiz = forms.ModelChoiceField(label="QCM", queryset=Quiz.objects.none())
    group = forms.ModelChoiceField(label="Groupe", queryset=Group.objects.all())
    per_group = forms.IntegerField(
        label="Questions affichées en même temps", min_value=1, max_value=6, initial=4
    )
    seconds = forms.IntegerField(
        label="Temps par question (s)", min_value=5, max_value=600, initial=30
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        field = self.fields["quiz"]
        assert isinstance(field, forms.ModelChoiceField)
        field.queryset = Quiz.by_title(Quiz.objects.filter(items__isnull=False).distinct())

    def save(self) -> Session:
        data = self.cleaned_data
        group = data["group"]
        return Session.launch(
            quiz_title=data["quiz"].title,
            group_name=group.name,
            questions=[q.frozen() for q in data["quiz"].ordered_questions()],
            students=[
                {"number": s.number, "student_id": s.student_id, "name": s.name}
                for s in group.students.all()
            ],
            per_group=data["per_group"],
            seconds=data["seconds"],
        )
