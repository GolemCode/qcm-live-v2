"""Boucle autonome : portails, publication, garde-fous et mesures, sans IA.

Chaque sous-commande est appelée par un workflow (`.github/workflows/`). Les fonctions pures
(en haut) sont testées dans tests/unit/test_loop.py ; les autres parlent à GitHub par `gh`.
Ce fichier est protégé : la boucle ne peut pas le modifier, et les contrôles requis
(`garde`, `preuve-rouge`) exécutent toujours sa version de `main`, jamais celle d'une PR.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET  # rapport JUnit produit par notre propre pytest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# --- Règles (pures) -------------------------------------------------------------------------

# Chemins qu'une PR de la boucle ne peut pas toucher : ce qui porte les garde-fous et les
# contrôles, et ce qui revient au commanditaire.
PROTECTED = (
    ".github/",
    ".claude/",
    "CLAUDE.md",
    "PLAN.md",
    "REX.md",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    ".env.test",
    ".gitignore",
    "scripts/",
    "tests/spec_check.py",
    "tests/conftest.py",
)
SPEC = "SPEC.md"
PENDING = "(à venir) "
UNTRUSTED_LABELS = {"boucle:humain", "proposition", "journal", "hors-boucle"}
BOT_LOGINS = {"github-actions", "github-actions[bot]", "app/github-actions"}
MAX_ATTEMPTS = 2
MAX_AGENT_RUNS_PER_NIGHT = 8
MAX_HUNTS_PER_NIGHT = 2
MAX_FINDINGS = 3
MAX_OPEN_BUGS = 5
BREAKER = 3
PARIS = ZoneInfo("Europe/Paris")


def is_protected(path: str) -> bool:
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in PROTECTED)


def spec_change_allowed(old: str, new: str) -> bool:
    """La seule modification permise de SPEC.md : retirer la marque `(à venir)`."""
    old_lines, new_lines = old.splitlines(), new.splitlines()
    if len(old_lines) != len(new_lines):
        return False
    return all(
        a == b or a.replace(PENDING, "", 1) == b for a, b in zip(old_lines, new_lines, strict=True)
    )


def forbidden_paths(changed: list[str], spec_before: str, spec_after: str) -> list[str]:
    bad = [p for p in changed if is_protected(p)]
    if SPEC in changed and not spec_change_allowed(spec_before, spec_after):
        bad.append(SPEC)
    return bad


def app_changed(changed: list[str]) -> bool:
    """Une PR qui ne touche que des tests et des textes ne change aucun comportement."""
    return any(not p.startswith("tests/") and not p.endswith(".md") for p in changed)


def junit_outcomes(xml: str) -> dict[str, int]:
    root = ET.fromstring(xml)  # noqa: S314 - fichier écrit par notre pytest, dans ce job
    counts = {"failed": 0, "error": 0, "passed": 0, "skipped": 0}
    for case in root.iter("testcase"):
        if case.find("failure") is not None:
            counts["failed"] += 1
        elif case.find("error") is not None:
            counts["error"] += 1
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        else:
            counts["passed"] += 1
    return counts


def metrics(result: dict) -> dict:
    usage = result.get("usage") or {}
    models = sorted((result.get("modelUsage") or {}).keys())
    return {
        "modèle": ", ".join(models) or "inconnu",
        "durée_s": round((result.get("duration_ms") or 0) / 1000),
        "tours": result.get("num_turns", 0),
        "entrée": usage.get("input_tokens", 0),
        "sortie": usage.get("output_tokens", 0),
        "cache_lu": usage.get("cache_read_input_tokens", 0),
        "cache_écrit": usage.get("cache_creation_input_tokens", 0),
        "coût_api_usd": round(result.get("total_cost_usd") or 0, 2),
        "erreur": bool(result.get("is_error")),
    }


def metrics_markdown(role: str, m: dict, wall_s: int) -> str:
    def n(value: int) -> str:
        return f"{value:,}".replace(",", " ")

    total = m["entrée"] + m["sortie"] + m["cache_lu"] + m["cache_écrit"]
    payload = json.dumps({"role": role, **m, "mur_s": wall_s}, ensure_ascii=False)
    return (
        f"<!-- mesure:{role} {payload} -->\n"
        f"**Mesure — {role}** : modèle `{m['modèle']}`, durée {m['durée_s']} s "
        f"(job : {wall_s} s), {m['tours']} tours, {n(total)} tokens "
        f"(entrée {n(m['entrée'])}, sortie {n(m['sortie'])}, cache lu {n(m['cache_lu'])}, "
        f"cache écrit {n(m['cache_écrit'])}), coût équivalent API {m['coût_api_usd']} $."
    )


def load_result(path: str) -> dict:
    """Résultat JSON de la CLI ; un agent qui n'a rien écrit compte comme une erreur."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"is_error": True, "result": "aucun résultat lisible de l'agent"}


def hit_usage_limit(result: dict) -> bool:
    text = f"{result.get('result', '')} {result.get('api_error_status', '')}".lower()
    return bool(result.get("is_error")) and any(k in text for k in ("limit", "429", "quota"))


def trusted(author: str, owner: str) -> bool:
    return author == owner or author in BOT_LOGINS


def choose_issue(issues: list[dict], owner: str, attempts: dict[int, int]) -> dict | None:
    """Le plus ancien ticket éligible, les `bug` avant le reste."""
    eligible = [
        i
        for i in issues
        if trusted(i["author"], owner)
        and not UNTRUSTED_LABELS & set(i["labels"])
        and attempts.get(i["number"], 0) < MAX_ATTEMPTS
    ]
    eligible.sort(key=lambda i: ("bug" not in i["labels"], i["createdAt"], i["number"]))
    return eligible[0] if eligible else None


def checks_state(rollup: list[dict], required: tuple[str, ...]) -> str:
    """`success`, `failure` ou `pending` pour les contrôles requis d'une PR."""
    by_name: dict[str, str] = {}
    for check in rollup:
        name = check.get("name") or check.get("context") or ""
        state = (check.get("conclusion") or check.get("state") or "").upper()
        if check.get("status") and check["status"].upper() != "COMPLETED":
            state = "PENDING"
        by_name[name] = state
    states = [by_name.get(name, "PENDING") for name in required]
    if any(s in {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"} for s in states):
        return "failure"
    if all(s in {"SUCCESS", "NEUTRAL", "SKIPPED"} for s in states):
        return "success"
    return "pending"


def fingerprint(finding: dict) -> str:
    text = f"{finding.get('exigence', '')}|{slug(finding.get('titre', ''))}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def slug(text: str, size: int = 40) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:size].strip("-") or "ticket"


def spec_domains(spec: str) -> list[str]:
    """Sections `### ` de la SPEC qui ont au moins une exigence active : un domaine de chasse."""
    domains, current, active = [], None, False
    for line in [*spec.splitlines(), "### fin"]:
        if line.startswith("### ") or line.startswith("## "):
            if current and active:
                domains.append(current)
            current, active = (line[4:].strip() if line.startswith("### ") else None), False
        elif line.startswith("- **[") and PENDING not in line:
            active = True
    return domains


def should_stop(retained_history: list[int], n_domains: int, open_queue: int) -> bool:
    """Arrêt : un tour complet des domaines sans constat retenu, et plus rien en file."""
    recent = retained_history[-n_domains:]
    return open_queue == 0 and n_domains > 0 and len(recent) == n_domains and not any(recent)


# --- GitHub ---------------------------------------------------------------------------------

REQUIRED_CHECKS = ("qualité", "tests", "preuve-rouge", "garde", "audit")


def sh(*args: str, check: bool = True, cwd: str | None = None) -> str:
    out = subprocess.run(args, capture_output=True, text=True, check=False, cwd=cwd)
    if check and out.returncode:
        sys.exit(f"échec : {' '.join(args)}\n{out.stderr[-2000:]}")
    return out.stdout


def gh_json(*args: str):
    return json.loads(sh("gh", *args) or "null")


def repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def owner() -> str:
    return os.environ["GITHUB_REPOSITORY_OWNER"]


def output(**values: object) -> None:
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        for key, value in values.items():
            f.write(f"{key}={value}\n")
    print(values)


def summary(text: str) -> None:
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as f:
        f.write(text + "\n\n")


def night_start_utc(now: datetime | None = None) -> str:
    """Début de la « nuit » en cours (18 h, heure de Paris) : les plafonds valent par nuit."""
    now = now or datetime.now(PARIS)
    start = now.replace(hour=18, minute=0, second=0, microsecond=0)
    if now < start:
        start -= timedelta(days=1)
    return start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_night(now: datetime | None = None) -> bool:
    """La boucle travaille de 22 h à 7 h, heure de Paris (décision du commanditaire)."""
    hour = (now or datetime.now(PARIS)).astimezone(PARIS).hour
    return hour >= 22 or hour < 7


def next_step(role: str, action: str, hint: str, published: bool) -> str:
    """Rôle à relancer à la fin d'un passage, ou "" pour s'arrêter.

    Une PR publiée se réveille seule (fin de son audit, fusion : `workflow_run`) ; un passage
    arrêté par la nuit, un plafond, la limite ou le disjoncteur ne relance rien.
    """
    if action in ("fix", "retry"):
        return "" if published else "correcteur"  # rien de publié : ticket suivant ou 2e essai
    if role == "chasseur" and action == "hunt":
        return "correcteur"
    return hint


def comments_since(since: str) -> list[dict]:
    pages = gh_json(
        "api", "--paginate", "--slurp", f"repos/{repo()}/issues/comments?since={since}&per_page=100"
    )
    return [c for page in pages for c in page]


def marker_count(comments: list[dict], role: str, issue: int | None = None) -> int:
    tag = f"<!-- mesure:{role} "
    return sum(
        1
        for c in comments
        if tag in c["body"] and (issue is None or c["issue_url"].endswith(f"/issues/{issue}"))
    )


def journal_issue() -> int:
    found = gh_json(
        "issue", "list", "--label", "journal", "--state", "all", "--json", "number", "--limit", "1"
    )
    if found:
        return found[0]["number"]
    url = sh(
        "gh",
        "issue",
        "create",
        "--title",
        "Journal de la boucle",
        "--label",
        "journal",
        "--body",
        "Bilan de chaque passage de la boucle autonome (chasse, arrêts, limites).",
    ).strip()
    return int(url.rsplit("/", 1)[1])


def comment(issue: int, body: str) -> None:
    sh("gh", "issue", "comment", str(issue), "--body", body)


def disable_loop(reason: str) -> None:
    for workflow in ("chasseur.yml", "correcteur.yml"):
        sh("gh", "workflow", "disable", workflow, check=False)
    comment(
        journal_issue(),
        f"**Boucle arrêtée** : {reason}\n\nPour la relancer : réactiver les workflows `chasseur` et `correcteur` (Actions → Enable workflow).",
    )


def issue_attempts(number: int) -> int:
    comments = gh_json(
        "api", "--paginate", "--slurp", f"repos/{repo()}/issues/{number}/comments?per_page=100"
    )
    return marker_count([c for page in comments for c in page], "correcteur")


def open_issues() -> list[dict]:
    raw = gh_json(
        "issue",
        "list",
        "--state",
        "open",
        "--limit",
        "300",
        "--json",
        "number,title,body,author,labels,createdAt",
    )
    return [
        {**i, "author": i["author"]["login"], "labels": [label["name"] for label in i["labels"]]}
        for i in raw
    ]


# --- Correcteur -----------------------------------------------------------------------------


def cmd_portail_correcteur(args: argparse.Namespace) -> None:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.force and not is_night():
        return output(action="none", reason="hors de la nuit")
    since = night_start_utc()
    comments = comments_since(since)
    if any("<!-- boucle:limite -->" in c["body"] for c in comments):
        return output(action="none", reason="limite d'usage atteinte cette nuit")
    if marker_count(comments, "correcteur") >= MAX_AGENT_RUNS_PER_NIGHT:
        return output(action="none", reason="plafond de la nuit atteint")

    closed = gh_json(
        "pr",
        "list",
        "--state",
        "closed",
        "--limit",
        "20",
        "--json",
        "headRefName,mergedAt,closedAt",
    )
    recent = [p for p in closed if p["headRefName"].startswith("boucle/")][:BREAKER]
    if len(recent) == BREAKER and not any(p["mergedAt"] for p in recent):
        disable_loop(f"{BREAKER} PR de la boucle fermées de suite sans fusion (disjoncteur).")
        return output(action="none", reason="disjoncteur")

    prs = gh_json(
        "pr", "list", "--state", "open", "--json", "number,headRefName,headRefOid,createdAt"
    )
    for pr in (p for p in prs if p["headRefName"].startswith("boucle/")):
        # Les contrôles lancés par workflow_dispatch sont sur le commit, pas dans l'agrégat de la PR.
        runs = gh_json("api", f"repos/{repo()}/commits/{pr['headRefOid']}/check-runs?per_page=100")
        state = checks_state(runs["check_runs"], REQUIRED_CHECKS)
        age_h = (datetime.now(UTC) - datetime.fromisoformat(pr["createdAt"])).total_seconds() / 3600
        if state != "failure" and age_h > 3:
            state = (
                "failure"  # contrôles absents ou PR verte mais non fusionnée : ne pas rester bloqué
            )
        if state != "failure":
            return output(action="none", reason=f"PR #{pr['number']} en cours ({state})")
        number = int(pr["headRefName"].split("/")[1].split("-")[0])
        if issue_attempts(number) < MAX_ATTEMPTS:
            logs = failure_logs(pr["headRefName"])
            issue = gh_json("issue", "view", str(number), "--json", "number,title,body,comments")
            audits = [c["body"] for c in issue["comments"] if c["body"].startswith("**Audit**")]
            (out_dir / "ticket.md").write_text(
                f"# Ticket #{number} : {issue['title']}\n\n{issue['body']}\n\n"
                f"## Échec des contrôles de la PR #{pr['number']} (2e essai)\n\n"
                + (f"### Dernier audit\n\n{audits[-1].split('<!--')[0]}\n\n" if audits else "")
                + f"### Journaux des étapes en échec\n\n```\n{logs}\n```\n",
                encoding="utf-8",
            )
            return output(action="retry", issue=number, branch=pr["headRefName"], pr=pr["number"])
        sh(
            "gh",
            "pr",
            "close",
            str(pr["number"]),
            "--comment",
            "Contrôles en échec après 2 essais : PR fermée par la boucle, ticket confié à un humain.",
        )
        sh("gh", "issue", "edit", str(number), "--add-label", "boucle:humain")
        comment(
            number,
            "La boucle n'a pas réussi à faire passer les contrôles en 2 essais : ticket confié à un humain (`boucle:humain`).",
        )
        return output(
            action="none", reason=f"PR #{pr['number']} fermée après 2 essais", next="correcteur"
        )

    issues = open_issues()
    attempts = {
        i["number"]: issue_attempts(i["number"]) for i in issues if trusted(i["author"], owner())
    }
    for number, count in attempts.items():
        if count >= MAX_ATTEMPTS and not any(
            i["number"] == number and "boucle:humain" in i["labels"] for i in issues
        ):
            sh("gh", "issue", "edit", str(number), "--add-label", "boucle:humain")
    chosen = choose_issue(issues, owner(), attempts)
    if chosen is None:
        return output(action="none", reason="aucun ticket éligible", next="chasseur")
    (out_dir / "ticket.md").write_text(
        f"# Ticket #{chosen['number']} : {chosen['title']}\n\n{chosen['body']}\n", encoding="utf-8"
    )
    output(
        action="fix",
        issue=chosen["number"],
        branch=f"boucle/{chosen['number']}-{slug(chosen['title'])}",
    )


def failure_logs(branch: str) -> str:
    runs = gh_json(
        "run", "list", "--branch", branch, "--limit", "10", "--json", "databaseId,conclusion,name"
    )
    text = []
    for run in runs:
        if run["conclusion"] == "failure":
            text.append(
                f"--- {run['name']} ---\n"
                + sh("gh", "run", "view", str(run["databaseId"]), "--log-failed", check=False)[
                    -6000:
                ]
            )
    return "\n".join(text)[-15000:] or "(journaux indisponibles)"


def cmd_publier_correcteur(args: argparse.Namespace) -> None:
    number, branch = args.issue, args.branch
    result = load_result(args.result)
    m = metrics(result)
    note = metrics_markdown("correcteur", m, args.wall)
    summary(note)
    comment(number, note)
    if hit_usage_limit(result):
        comment(
            journal_issue(),
            "<!-- boucle:limite -->\nLimite d'usage atteinte : le correcteur s'arrête pour cette nuit.",
        )
    commits = sh("git", "rev-list", "--count", f"{args.base}..HEAD").strip()
    if commits == "0":
        return comment(number, "L'agent n'a produit aucun commit lors de cet essai.")
    changed = sh("git", "diff", "--name-only", "origin/main...HEAD").split()
    spec_before = sh("git", "show", f"origin/main:{SPEC}")
    spec_after = Path(SPEC).read_text(encoding="utf-8")
    bad = forbidden_paths(changed, spec_before, spec_after)
    if bad:
        sh("gh", "issue", "edit", str(number), "--add-label", "boucle:humain")
        if args.pr:
            sh("gh", "pr", "close", str(args.pr))
        return comment(
            number,
            "Correction refusée sans publication : elle touche des fichiers protégés "
            f"({', '.join(bad)}). Ticket confié à un humain.",
        )
    sh("git", "push", "--force", "origin", f"HEAD:refs/heads/{branch}")
    pr = args.pr
    if not pr:
        title = gh_json("issue", "view", str(number), "--json", "title")["title"]
        body = (
            f"Closes #{number}\n\nPR ouverte par la boucle autonome. Fusion automatique quand les "
            f"contrôles requis sont verts.\n\n## Compte rendu de l'agent\n\n{str(result.get('result', ''))[:6000]}\n\n{note}"
        )
        url = sh(
            "gh",
            "pr",
            "create",
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            f"Ticket #{number} : {title}",
            "--body",
            body,
            "--label",
            "boucle",
        ).strip()
        pr = int(url.rsplit("/", 1)[1])
    # Poussée et PR faites avec BOUCLE_TOKEN : les contrôles `pull_request` partent d'eux-mêmes.
    sh("gh", "pr", "merge", str(pr), "--auto", "--squash")
    output(published="true")
    summary(f"PR #{pr} publiée sur `{branch}`, fusion automatique activée.")


# --- Contrôles requis -----------------------------------------------------------------------


def cmd_garde(args: argparse.Namespace) -> None:
    if not args.branch.startswith("boucle/"):
        return print(f"Branche {args.branch} : PR humaine, rien à garder.")
    changed = sh("git", "diff", "--name-only", f"{args.base}...HEAD").split()
    before = sh("git", "show", f"{args.base}:{SPEC}")
    bad = forbidden_paths(changed, before, Path(SPEC).read_text(encoding="utf-8"))
    if bad:
        sys.exit("Fichiers protégés modifiés par la boucle : " + ", ".join(bad))
    print(f"{len(changed)} fichiers modifiés, aucun protégé.")


def cmd_preuve_rouge(args: argparse.Namespace) -> None:
    if not args.branch.startswith("boucle/"):
        return print(f"Branche {args.branch} : PR humaine, pas de preuve exigée.")
    changed = sh("git", "diff", "--name-only", "--diff-filter=d", f"{args.base}...HEAD").split()
    if not app_changed(changed):
        return print("Seuls des tests ou des textes changent : aucun comportement à prouver.")
    tests = [
        p
        for p in changed
        if p.startswith("tests/") and Path(p).name.startswith("test_") and p.endswith(".py")
    ]
    if not tests:
        sys.exit(
            "Le code change, mais aucun test n'est ajouté ni modifié : rien ne prouve la correction."
        )
    worktree = Path(args.workdir)
    sh("git", "worktree", "add", "--detach", str(worktree), args.base)
    for path in (p for p in changed if p.startswith("tests/")):
        (worktree / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, worktree / path)
    report = worktree / "preuve.xml"
    subprocess.run(
        [
            "uv",
            "run",
            "--env-file",
            ".env.test",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            f"--junitxml={report}",
            *tests,
        ],
        cwd=worktree,
        check=False,
    )
    counts = junit_outcomes(report.read_text()) if report.exists() else {"failed": 0, "error": 0}
    print(f"Sur le code de main : {counts}")
    if counts["failed"] < 1:
        sys.exit(
            "Aucun test nouveau ou modifié n'échoue par une assertion sur le code de main : "
            "la correction n'est pas prouvée (une erreur d'import ou de chargement ne compte pas)."
        )
    print("Preuve rouge : au moins un test échoue sur main et passe sur la PR.")


# --- Chasseur -------------------------------------------------------------------------------


def hunt_history(journal: int) -> list[int]:
    pages = gh_json(
        "api", "--paginate", "--slurp", f"repos/{repo()}/issues/{journal}/comments?per_page=100"
    )
    history = []
    for c in (c for page in pages for c in page):
        found = re.search(r"<!-- chasse retenus=(\d+) -->", c["body"])
        if found:
            history.append(int(found.group(1)))
    return history


def cmd_portail_chasseur(args: argparse.Namespace) -> None:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.force and not is_night():
        return output(action="none", reason="hors de la nuit")
    journal = journal_issue()
    history = hunt_history(journal)
    domains = spec_domains(Path(SPEC).read_text(encoding="utf-8"))
    issues = open_issues()
    queue = [
        i
        for i in issues
        if trusted(i["author"], owner()) and not UNTRUSTED_LABELS & set(i["labels"])
    ]
    if should_stop(history, len(domains), len(queue)):
        disable_loop(
            f"un tour complet des {len(domains)} domaines de la SPEC sans constat retenu, et plus aucun ticket en file."
        )
        return output(action="none", reason="arrêt : plus rien d'utile à trouver")
    comments = comments_since(night_start_utc())
    if any("<!-- boucle:limite -->" in c["body"] for c in comments):
        return output(action="none", reason="limite d'usage atteinte cette nuit")
    if marker_count(comments, "chasseur") >= MAX_HUNTS_PER_NIGHT and not args.force:
        return output(action="none", reason="plafond de la nuit atteint")
    open_bugs = [i for i in queue if "bug" in i["labels"]]
    if len(open_bugs) >= MAX_OPEN_BUGS:
        return output(
            action="none", reason=f"{len(open_bugs)} bugs déjà en file", next="correcteur"
        )
    domain = domains[len(history) % len(domains)]
    known = gh_json("issue", "list", "--state", "all", "--limit", "300", "--json", "title,author")
    titles = [i["title"] for i in known if trusted(i["author"]["login"], owner())]
    (out_dir / "contexte.md").write_text(
        f"Domaine de ce passage : « {domain} »\n\nTickets déjà connus (ne pas les reproposer) :\n"
        + "\n".join(f"- {t}" for t in titles)
        + "\n",
        encoding="utf-8",
    )
    output(action="hunt", domain=domain)


def cmd_reproduire(args: argparse.Namespace) -> None:
    findings = (
        json.loads(Path(args.findings).read_text(encoding="utf-8"))[:MAX_FINDINGS]
        if Path(args.findings).exists()
        else []
    )
    verdicts = []
    for index, finding in enumerate(findings):
        folder = "e2e" if finding.get("type") == "e2e" else "unit"
        path = Path("tests") / folder / f"test_chasse_{index}.py"
        path.write_text(str(finding.get("test", "")), encoding="utf-8")
        report = Path(f"chasse-{index}.xml")
        run = subprocess.run(
            [
                "uv",
                "run",
                "--env-file",
                ".env.test",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-q",
                f"--junitxml={report}",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        counts = (
            junit_outcomes(report.read_text()) if report.exists() else {"failed": 0, "error": 1}
        )
        verdicts.append(
            {
                **finding,
                "chemin": str(path),
                "issue_pytest": counts,
                "reproduit": counts["failed"] >= 1,
                "sortie": run.stdout[-3000:],
            }
        )
        path.unlink()
    Path(args.out).write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps([{k: v["issue_pytest"]} for k, v in enumerate(verdicts)]))


def cmd_publier_chasseur(args: argparse.Namespace) -> None:
    verdicts = (
        json.loads(Path(args.verdicts).read_text(encoding="utf-8"))
        if Path(args.verdicts).exists()
        else []
    )
    result = load_result(args.result)
    known = gh_json("issue", "list", "--state", "all", "--limit", "500", "--json", "body")
    seen = {
        m for i in known for m in re.findall(r"<!-- empreinte:([0-9a-f]{16}) -->", i["body"] or "")
    }
    created = []
    for v in verdicts:
        mark = fingerprint(v)
        if not v["reproduit"] or mark in seen or len(created) >= MAX_FINDINGS:
            continue
        seen.add(mark)
        body = (
            f"<!-- empreinte:{mark} -->\n**Exigence** : {v.get('exigence', '?')}\n\n"
            f"**Constat** : {v.get('constat', '')}\n\n**Attendu** : {v.get('attendu', '')}\n\n"
            f"**Reproduction** (`{v['chemin']}`, échoue sur `main` : {v['issue_pytest']}) :\n\n"
            f"```python\n{v.get('test', '')}\n```\n\n<details><summary>Sortie de pytest</summary>\n\n```\n{v['sortie']}\n```\n</details>\n\n"
            "Ticket ouvert par le chasseur de la boucle autonome, après reproduction automatique."
        )
        url = sh(
            "gh",
            "issue",
            "create",
            "--title",
            f"[{v.get('exigence', '?')}] {v.get('titre', 'Écart à la spec')}"[:200],
            "--body",
            body,
            "--label",
            "bug",
            "--label",
            "boucle",
        ).strip()
        created.append(url)
    m = metrics(result)
    note = metrics_markdown("chasseur", m, args.wall)
    rejected = len(verdicts) - len(created)
    comment(
        journal_issue(),
        f"<!-- chasse retenus={len(created)} -->\n**Chasse — {args.domain}** : "
        f"{len(verdicts)} constat(s) proposé(s), {len(created)} ticket(s) ouvert(s), {rejected} écarté(s) "
        f"(non reproduit, doublon ou plafond).\n"
        + "".join(f"- {u}\n" for u in created)
        + "\n"
        + note,
    )
    summary(note)
    if hit_usage_limit(result):
        comment(
            journal_issue(), "<!-- boucle:limite -->\nLimite d'usage atteinte pendant la chasse."
        )


# --- Mesures --------------------------------------------------------------------------------


def cmd_mesures(args: argparse.Namespace) -> None:
    rows = []
    for c in comments_since("2026-01-01T00:00:00Z"):
        found = re.search(r"<!-- mesure:(\w+) (\{.*?\}) -->", c["body"])
        if found:
            try:
                data = json.loads(found.group(2))
            except ValueError:
                continue  # mesures des tout premiers cycles, au JSON abîmé
            rows.append((c["created_at"][:16], c["issue_url"].rsplit("/", 1)[1], data))
    print("| date | ticket | rôle | modèle | durée (s) | tours | tokens | coût API ($) |")
    print("|---|---|---|---|---|---|---|---|")
    for date, issue, d in rows:
        tokens = d["entrée"] + d["sortie"] + d["cache_lu"] + d["cache_écrit"]
        print(
            f"| {date} | #{issue} | {d['role']} | {d['modèle']} | {d['durée_s']} | {d['tours']} | {tokens} | {d['coût_api_usd']} |"
        )


def cmd_relancer(args: argparse.Namespace) -> None:
    role = next_step(args.role, args.action, args.next, args.published == "true")
    if not role:
        return print(f"{args.role} ({args.action}) : pas de relance.")
    sh("gh", "api", f"repos/{repo()}/dispatches", "-f", f"event_type={role}")
    print(f"{args.role} ({args.action}) : relance du {role}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("portail-correcteur")
    p.add_argument("--out", default="boucle")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_portail_correcteur)
    p = sub.add_parser("publier-correcteur")
    for name in ("--issue", "--pr", "--wall"):
        p.add_argument(name, type=int, default=0)
    p.add_argument("--branch", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--result", required=True)
    p.set_defaults(func=cmd_publier_correcteur)
    for name, func in (("garde", cmd_garde), ("preuve-rouge", cmd_preuve_rouge)):
        p = sub.add_parser(name)
        p.add_argument("--base", required=True)
        p.add_argument("--branch", required=True)
        p.add_argument("--workdir", default="/tmp/preuve-base")  # noqa: S108 - runner jetable
        p.set_defaults(func=func)
    p = sub.add_parser("portail-chasseur")
    p.add_argument("--out", default="boucle")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_portail_chasseur)
    p = sub.add_parser("reproduire")
    p.add_argument("--findings", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_reproduire)
    p = sub.add_parser("publier-chasseur")
    p.add_argument("--verdicts", required=True)
    p.add_argument("--result", required=True)
    p.add_argument("--domain", required=True)
    p.add_argument("--wall", type=int, default=0)
    p.set_defaults(func=cmd_publier_chasseur)
    p = sub.add_parser("relancer")
    for name in ("--role", "--action", "--next", "--published"):
        p.add_argument(name, default="")
    p.set_defaults(func=cmd_relancer)
    p = sub.add_parser("report")
    p.set_defaults(func=cmd_mesures)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
