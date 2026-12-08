import json
from datetime import datetime

from scripts.loop.boucle import (
    PARIS,
    app_changed,
    checks_state,
    choose_issue,
    fingerprint,
    forbidden_paths,
    hit_usage_limit,
    is_night,
    is_protected,
    junit_outcomes,
    load_result,
    metrics,
    metrics_markdown,
    next_step,
    night_start_utc,
    should_stop,
    slug,
    spec_change_allowed,
    spec_domains,
)

SPEC = "- **[AAA-01]** (à venir) Fait A.\n- **[BBB-01]** Fait B.\n"


def test_protected_paths():
    for path in (
        ".github/workflows/ci.yml",
        ".github/actions/setup/action.yml",
        "Makefile",
        "scripts/loop/boucle.py",
        "tests/spec_check.py",
        ".claude/skills/x.md",
        "uv.lock",
    ):
        assert is_protected(path), path
    for path in (
        "live/views.py",
        "tests/e2e/test_flow.py",
        "tests/e2e/conftest.py",
        "SPEC.md",
        "config/settings.py",
    ):
        assert not is_protected(path), path


def test_spec_only_loses_pending_marks():
    assert spec_change_allowed(SPEC, SPEC.replace("(à venir) ", ""))
    assert not spec_change_allowed(SPEC, SPEC.replace("Fait B", "Fait C"))
    assert not spec_change_allowed(SPEC, SPEC + "- **[CCC-01]** Nouveau.\n")
    assert not spec_change_allowed(SPEC.replace("(à venir) ", ""), SPEC)  # ajouter une marque
    assert forbidden_paths(["SPEC.md", "live/x.py"], SPEC, SPEC.replace("Fait B", "")) == [
        "SPEC.md"
    ]
    assert forbidden_paths(["Makefile", "live/x.py"], SPEC, SPEC) == ["Makefile"]


def test_app_changed():
    assert app_changed(["live/views.py", "tests/e2e/test_x.py"])
    assert not app_changed(["tests/e2e/test_x.py", "SPEC.md"])


def test_junit_counts_failures_apart_from_errors():
    xml = """<testsuites><testsuite>
      <testcase name="a"><failure message="assert"/></testcase>
      <testcase name="b"><error message="ImportError"/></testcase>
      <testcase name="c"/><testcase name="d"><skipped/></testcase>
    </testsuite></testsuites>"""
    assert junit_outcomes(xml) == {"failed": 1, "error": 1, "passed": 1, "skipped": 1}


RESULT = {
    "duration_ms": 61234,
    "num_turns": 12,
    "total_cost_usd": 1.234,
    "is_error": False,
    "usage": {
        "input_tokens": 10,
        "output_tokens": 2000,
        "cache_read_input_tokens": 50000,
        "cache_creation_input_tokens": 3000,
    },
    "modelUsage": {"claude-opus-5-5": {}},
}


def test_metrics_and_markdown():
    m = metrics(RESULT)
    assert m == {
        "modèle": "claude-opus-5-5",
        "durée_s": 61,
        "tours": 12,
        "entrée": 10,
        "sortie": 2000,
        "cache_lu": 50000,
        "cache_écrit": 3000,
        "coût_api_usd": 1.23,
        "erreur": False,
    }
    text = metrics_markdown("correcteur", m, 300)
    assert text.startswith("<!-- mesure:correcteur {")
    payload = text.split(" ", 2)[2].split(" -->")[0]
    assert json.loads(payload)["sortie"] == 2000
    assert "55 010 tokens" in text and "`claude-opus-5-5`" in text
    assert metrics({})["modèle"] == "inconnu"


def test_usage_limit():
    assert hit_usage_limit({"is_error": True, "result": "Claude usage limit reached"})
    assert not hit_usage_limit({"is_error": False, "result": "limit"})


def issue(number, author="GolemCode", labels=(), created="2026-12-06T10:00:00Z"):
    return {"number": number, "author": author, "labels": list(labels), "createdAt": created}


def test_choose_issue_trust_priority_attempts():
    issues = [
        issue(1, created="2026-12-01T00:00:00Z", labels=["exigence"]),
        issue(2, author="inconnu", labels=["bug"]),
        issue(3, author="app/github-actions", labels=["bug", "boucle"]),
        issue(4, labels=["bug", "boucle:humain"]),
        issue(5, labels=["bug"], created="2026-12-07T00:00:00Z"),
    ]
    assert (choose_issue(issues, "GolemCode", {}) or {}).get(
        "number"
    ) == 3  # bug fiable le plus ancien
    assert (choose_issue(issues, "GolemCode", {3: 2}) or {}).get("number") == 5
    assert (choose_issue(issues, "GolemCode", {3: 2, 5: 2}) or {}).get("number") == 1
    assert choose_issue([issues[1]], "GolemCode", {}) is None


def test_checks_state():
    required = ("qualité", "tests")
    ok = {"name": "qualité", "status": "COMPLETED", "conclusion": "SUCCESS"}
    assert checks_state([ok, {**ok, "name": "tests"}], required) == "success"
    assert checks_state([ok], required) == "pending"  # contrôle absent : en attente
    assert (
        checks_state([ok, {"name": "tests", "status": "IN_PROGRESS", "conclusion": ""}], required)
        == "pending"
    )
    assert (
        checks_state([ok, {**ok, "name": "tests", "conclusion": "FAILURE"}], required) == "failure"
    )
    api = [  # format de l'API check-runs : minuscules
        {"name": "qualité", "status": "completed", "conclusion": "success"},
        {"name": "tests", "status": "completed", "conclusion": "failure"},
    ]
    assert checks_state(api, required) == "failure"


def test_fingerprint_and_slug():
    a = {"exigence": "ETU-07", "titre": "Réponse acceptée après la fin"}
    assert fingerprint(a) == fingerprint({**a, "titre": "réponse  acceptée après la FIN !"})
    assert fingerprint(a) != fingerprint({**a, "exigence": "ETU-04"})
    assert slug("Écart : téléphone & tableau") == "ecart-telephone-tableau"


def test_spec_domains_only_with_active_requirements():
    spec = (
        "## 2\n### Un\n- **[AAA-01]** x\n### Deux\n- **[BBB-01]** (à venir) y\n"
        "### Trois\n- **[CCC-01]** z\n## 3\n"
    )
    assert spec_domains(spec) == ["Un", "Trois"]


def test_should_stop_after_a_full_empty_round():
    assert should_stop([2, 0, 0, 0], 3, 0)
    assert not should_stop([0, 0, 1], 3, 0)
    assert not should_stop([0, 0], 3, 0)  # tour incomplet
    assert not should_stop([0, 0, 0], 3, 4)  # file non vide


def test_night_starts_at_18h_paris():
    assert night_start_utc(datetime(2026, 12, 6, 23, 0, tzinfo=PARIS)) == "2026-12-06T17:00:00Z"
    assert night_start_utc(datetime(2026, 12, 7, 3, 0, tzinfo=PARIS)) == "2026-12-06T17:00:00Z"
    assert night_start_utc(datetime(2026, 7, 7, 3, 0, tzinfo=PARIS)) == "2026-07-06T16:00:00Z"


def test_unreadable_result_counts_as_error(tmp_path):
    empty = tmp_path / "result.json"
    empty.write_text("")
    assert load_result(str(empty))["is_error"]
    assert load_result(str(tmp_path / "absent.json"))["is_error"]
    empty.write_text('{"num_turns": 3}')
    assert load_result(str(empty)) == {"num_turns": 3}


def test_night_window_paris():
    assert is_night(datetime(2026, 12, 6, 22, 0, tzinfo=PARIS))
    assert is_night(datetime(2026, 12, 7, 6, 59, tzinfo=PARIS))
    assert not is_night(datetime(2026, 12, 7, 7, 0, tzinfo=PARIS))
    assert not is_night(datetime(2026, 12, 6, 21, 59, tzinfo=PARIS))


def test_next_step_keeps_the_night_going_without_spinning():
    assert next_step("correcteur", "fix", "", published=True) == ""  # la PR se réveillera seule
    assert next_step("correcteur", "fix", "", published=False) == "correcteur"
    assert next_step("correcteur", "retry", "", published=False) == "correcteur"
    assert next_step("correcteur", "none", "chasseur", published=False) == "chasseur"
    assert next_step("correcteur", "none", "", published=False) == ""  # nuit, plafond, PR en cours
    assert next_step("chasseur", "hunt", "", published=False) == "correcteur"
    assert next_step("chasseur", "none", "correcteur", published=False) == "correcteur"
    assert next_step("chasseur", "none", "", published=False) == ""
