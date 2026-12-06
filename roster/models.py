from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import models

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class Group(models.Model):
    name = models.CharField(max_length=100, unique=True)

    if TYPE_CHECKING:
        students: RelatedManager[Student]

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Student(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="students")
    number = models.PositiveSmallIntegerField()  # n° de liste : l'identifiant dans l'application
    student_id = models.CharField(
        max_length=20, blank=True
    )  # jamais projeté ni montré au téléphone
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["group", "number"], name="unique_number")]
