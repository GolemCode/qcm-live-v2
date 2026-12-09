"""Lecture du CSV d'un groupe, sans Django : SPEC.md §2 bis (GRP-02, GRP-05).

En-tête `n°;numéro étudiant;nom`, puis une ligne par étudiant. Tout le fichier est refusé à la
première erreur trouvée ; le message désigne chaque ligne fautive une fois, avec tous ses défauts.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass

MAX_STUDENTS = 70
SHOWN_ERRORS = 20
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
NEWLINE = re.compile(r"\r\n|\r|\n")  # str.splitlines() couperait aussi sur \x0c, \x85…
NUMBER = re.compile(r"[0-9]{1,3}")


@dataclass(frozen=True)
class Row:
    number: int
    student_id: str
    name: str


class CsvError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        shown = errors[:SHOWN_ERRORS]
        if len(errors) > SHOWN_ERRORS:
            shown.append(f"… et {len(errors) - SHOWN_ERRORS} autres lignes fautives.")
        super().__init__("\n".join(shown))
        self.errors = shown


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # anciens exports d'Excel


def _normalise(cell: str) -> str:
    text = unicodedata.normalize("NFKD", cell.strip().lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.replace("º", "°").split())


HEADER = (("n°", "no", "no°"), ("numero etudiant",), ("nom",))
TOO_LONG = "champ trop long (nom de 200 caractères au plus)"


def _cells(line: str, delimiter: str) -> list[str] | None:
    """Les cellules d'une ligne ; None si un champ dépasse la limite du module csv."""
    try:
        return [c.strip() for c in next(csv.reader([line], delimiter=delimiter))]
    except csv.Error:
        return None


def parse(data: bytes) -> list[Row]:
    lines = [(n, line) for n, line in enumerate(NEWLINE.split(_decode(data)), 1) if line.strip()]
    if not lines:
        raise CsvError(["Le fichier ne contient aucun étudiant."])
    delimiter = ";" if ";" in lines[0][1] else ","
    table = [(n, _cells(line, delimiter)) for n, line in lines]
    for _, cells in table:
        while cells is not None and len(cells) > 3 and not cells[-1]:
            cells.pop()
    head_line, head = table[0]
    if (
        head is None
        or len(head) != 3
        or any(_normalise(c) not in ok for c, ok in zip(head, HEADER, strict=True))
    ):
        raise CsvError([f"Ligne {head_line} : en-tête attendu « n°;numéro étudiant;nom »."])
    rows, errors = [], []
    numbers: set[int] = set()
    ids: set[str] = set()
    for line, cells in table[1:]:
        if cells is None:
            errors.append(f"Ligne {line} : {TOO_LONG}.")
            continue
        if len(cells) != 3:
            errors.append(f"Ligne {line} : format incorrect (3 colonnes attendues).")
            continue
        raw_number, student_id, name = cells
        faults = []
        if not NUMBER.fullmatch(raw_number) or not 1 <= int(raw_number) <= 999:
            faults.append("n° invalide (entier de 1 à 999)")
        elif int(raw_number) in numbers:
            faults.append(f"n° {int(raw_number)} en double")
        else:
            numbers.add(int(raw_number))
        if len(student_id) > 20 or CONTROL.search(student_id):
            faults.append("numéro étudiant invalide (20 caractères au plus)")
        elif student_id and student_id in ids:
            faults.append(f"numéro étudiant {student_id} en double")
        ids.add(student_id)
        if not name or len(name) > 200 or CONTROL.search(name):
            faults.append("nom vide ou invalide")
        if faults:
            errors.append(f"Ligne {line} : {' ; '.join(faults)}.")
        elif not errors:
            rows.append(Row(int(raw_number), student_id, name))
    if not errors and not rows:
        errors.append("Le fichier ne contient aucun étudiant.")
    if not errors and len(rows) > MAX_STUDENTS:
        errors.append(f"Le fichier contient {len(rows)} étudiants : {MAX_STUDENTS} au plus.")
    if errors:
        raise CsvError(errors)
    return rows
