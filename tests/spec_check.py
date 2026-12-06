"""Traçabilité SPEC.md : chaque exigence active a au moins un test E2E passé.

Une exigence est une ligne `- **[XXX-nn]** …` ; marquée `(à venir)`, elle n'est pas encore
exigée. Un test s'y rattache par `@pytest.mark.spec("XXX-nn")`. Avec `--spec-check`, la session
échoue si une exigence active n'a aucun test de `tests/e2e` passé, ou si un test cite une
exigence inconnue. Ce fichier est protégé : la boucle ne peut pas le modifier (PLAN.md).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SPEC = Path(__file__).resolve().parent.parent / "SPEC.md"
REQUIREMENT = re.compile(r"^- \*\*\[([A-Z]{3}-\d{2})\]\*\*(.*)$", re.MULTILINE)
PENDING = "(à venir)"


def parse_spec(text: str) -> dict[str, bool]:
    """Identifiant → exigence active ?"""
    return {m.group(1): PENDING not in m.group(2) for m in REQUIREMENT.finditer(text)}


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--spec-check",
        action="store_true",
        help="Échoue si une exigence active de SPEC.md n'a aucun test E2E passé.",
    )


_passed: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    known = parse_spec(SPEC.read_text(encoding="utf-8"))
    for item in items:
        for mark in item.iter_markers("spec"):
            if mark.args[0] not in known:
                raise pytest.UsageError(f"{item.nodeid} : exigence inconnue {mark.args[0]}")


def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> None:
    if call.when == "call" and call.excinfo is None and "tests/e2e/" in item.nodeid:
        _passed.update(mark.args[0] for mark in item.iter_markers("spec"))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not session.config.getoption("--spec-check"):
        return
    active = [i for i, ok in parse_spec(SPEC.read_text(encoding="utf-8")).items() if ok]
    missing = sorted(set(active) - _passed)
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if missing:
        if reporter:
            reporter.write_line(f"Exigences actives sans test E2E passé : {', '.join(missing)}")
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    elif reporter:
        reporter.write_line(f"Couverture de la spec : {len(active)} exigences actives, toutes OK.")
