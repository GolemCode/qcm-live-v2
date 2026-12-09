import pytest

from roster.csv_import import CsvError, parse

HEADER = "n°;numéro étudiant;nom\n"


def test_reads_rows_keeps_leading_zeros_and_empty_id():
    rows = parse((HEADER + "12;0021904567;DUPONT Jeanne\n13;;MARTIN Paul\n").encode())
    assert [(r.number, r.student_id, r.name) for r in rows] == [
        (12, "0021904567", "DUPONT Jeanne"),
        (13, "", "MARTIN Paul"),
    ]


def test_header_variants_comma_bom_cp1252_blank_lines_trailing_columns():
    data = "﻿Nº , Numéro  Etudiant,NOM\n\n1,,Élodie;\n".replace(";", ",")
    assert parse(data.encode())[0].name == "Élodie"
    assert parse((HEADER + "1;;Hélène\n").encode("cp1252"))[0].name == "Hélène"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("1;;A\n1;;B\n", "Ligne 3 : n° 1 en double."),
        ("0;;A\n", "Ligne 2 : n° invalide"),
        ("1000;;A\n", "Ligne 2 : n° invalide"),
        ("x;;A\n", "Ligne 2 : n° invalide"),
        ("1;a;A\n2;a;B\n", "Ligne 3 : numéro étudiant a en double."),
        ("1;" + "9" * 21 + ";A\n", "Ligne 2 : numéro étudiant invalide"),
        ("1;;\n", "Ligne 2 : nom vide"),
        ("1;A\n", "Ligne 2 : format incorrect"),
        ("", "aucun étudiant"),
    ],
)
def test_refusals(body, message):
    with pytest.raises(CsvError) as error:
        parse((HEADER + body).encode())
    assert message in str(error.value)


def test_missing_header_refused():
    with pytest.raises(CsvError, match="en-tête attendu"):
        parse(b"1;;A\n")


def test_limits_70_students_and_20_errors():
    ok = HEADER + "".join(f"{i};;N{i}\n" for i in range(1, 71))
    assert len(parse(ok.encode())) == 70
    with pytest.raises(CsvError, match="71 étudiants"):
        parse((ok + "71;;N71\n").encode())
    with pytest.raises(CsvError) as error:
        parse((HEADER + "x;;A\n" * 25).encode())
    assert len(error.value.errors) == 21 and "5 autres" in error.value.errors[-1]


def test_refused_csv_designates_the_first_twenty_faulty_lines():
    # 25 lignes fautives, chacune avec deux défauts (n° invalide et nom vide) : GRP-02.
    body = "".join(f"x{i};;\n" for i in range(25))
    with pytest.raises(CsvError) as raised:
        parse((HEADER + body).encode())
    errors = raised.value.errors
    # L'en-tête est la ligne 1 ; les lignes fautives sont les lignes 2 à 26 : les 20 premières.
    assert [e.split(" : ")[0] for e in errors[:20]] == [f"Ligne {n}" for n in range(2, 22)]
    assert "n° invalide" in errors[0] and "nom vide" in errors[0]
    assert errors[20:] == ["… et 5 autres lignes fautives."]


def test_very_long_line_is_refused_with_a_message_not_a_crash():
    # Un champ de plus de 131 072 caractères dépasse la limite du module csv : GRP-02.
    body = "1;;A\n2;;" + "A" * 200_000 + "\n3;;B\n"
    with pytest.raises(CsvError) as raised:
        parse((HEADER + body).encode())
    assert raised.value.errors == ["Ligne 3 : champ trop long (nom de 200 caractères au plus)."]


def test_very_long_header_is_refused_as_a_missing_header():
    with pytest.raises(CsvError, match="Ligne 1 : en-tête attendu"):
        parse(("A" * 200_000 + "\n1;;A\n").encode())


@pytest.mark.parametrize("separator", ["\x0c", "\x0b", "\x1c", "\x1d", "\x1e", "\x85", " ", " "])
def test_line_numbers_are_file_line_numbers_despite_unusual_separators(separator):
    # Seuls \n, \r\n et \r séparent les lignes : un autre caractère reste dans le nom (GRP-02).
    with pytest.raises(CsvError) as raised:
        parse((HEADER + f"1;;A{separator}B\n2;;\n3;;C\r\n4;;\r5;;D\n").encode())
    assert raised.value.errors == [
        "Ligne 2 : nom vide ou invalide.",
        "Ligne 3 : nom vide ou invalide.",
        "Ligne 5 : nom vide ou invalide.",
    ]
