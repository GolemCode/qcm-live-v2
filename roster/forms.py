from django import forms
from django.db import transaction

from roster.csv_import import CsvError, parse
from roster.models import Group, Student


class GroupImportForm(forms.Form):
    name = forms.CharField(label="Nom du groupe", max_length=100)
    file = forms.FileField(label="Fichier CSV (n°;numéro étudiant;nom)")

    def clean_name(self) -> str:
        name = self.cleaned_data["name"].strip()
        if Group.objects.filter(name=name).exists():
            raise forms.ValidationError("Un groupe porte déjà ce nom.")
        return name

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > 1_000_000:
            raise forms.ValidationError("Fichier de 1 Mo au plus.")
        try:
            self.rows = parse(upload.read())
        except CsvError as error:
            raise forms.ValidationError(error.errors) from error
        return upload

    @transaction.atomic
    def save(self) -> Group:
        group = Group.objects.create(name=self.cleaned_data["name"])
        Student.objects.bulk_create(
            Student(group=group, number=r.number, student_id=r.student_id, name=r.name)
            for r in self.rows
        )
        return group
