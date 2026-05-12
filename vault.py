"""Reads and writes to the LifeOS vault on GitHub."""

import os
from datetime import date, datetime
from pathlib import Path
from github import Github, GithubException

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")  # e.g. "username/LifeOS"
USE_GITHUB = bool(GITHUB_TOKEN and GITHUB_REPO)

if USE_GITHUB:
    _gh = Github(GITHUB_TOKEN)
    _repo = _gh.get_repo(GITHUB_REPO)

# Local fallback
_LOCAL_VAULT = Path(os.getenv("VAULT_PATH", r"C:\Users\roman\LifeOS"))


def _today() -> str:
    return date.today().isoformat()


def _now() -> str:
    return datetime.now().strftime("%H:%M")


# --- GitHub helpers ---

def _gh_read(path: str) -> str | None:
    try:
        content = _repo.get_contents(path)
        return content.decoded_content.decode("utf-8")
    except GithubException:
        return None


def _gh_write(path: str, content: str, message: str):
    try:
        existing = _repo.get_contents(path)
        _repo.update_file(path, message, content, existing.sha)
    except GithubException:
        _repo.create_file(path, message, content)


def _gh_append(path: str, text: str, message: str):
    existing = _gh_read(path) or ""
    _gh_write(path, existing + text, message)


# --- Local helpers ---

def _local_append(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def _local_read(path: Path) -> str | None:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None


# --- Public API ---

def log_food(item: str, nutrients: str, hair_rating: str, tip: str):
    rel = f"health/food-log/{_today()}.md"
    entry = f"## {_now()} — {item}\n\n**Nutrients:** {nutrients}\n**Hair health:** {hair_rating}\n**Tip:** {tip}\n\n"
    header = f"---\ntype: entity\ndomain: health\ntags: [food-log]\ncreated: {_today()}\nupdated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n# Food Log — {_today()}\n\n"

    if USE_GITHUB:
        existing = _gh_read(rel)
        content = (existing or header) + entry
        _gh_write(rel, content, f"food log: {item}")
    else:
        path = _LOCAL_VAULT / rel
        if not path.exists():
            _local_append(path, header)
        _local_append(path, entry)


def log_supplement(name: str, dose: str, notes: str):
    rel_log = f"health/food-log/{_today()}.md"
    rel_sup = f"health/supplements/{name.lower().replace(' ', '-')}.md"
    entry = f"## {_now()} — 💊 {name} ({dose})\n\n{notes}\n\n"
    header = f"---\ntype: entity\ndomain: health\ntags: [food-log]\ncreated: {_today()}\nupdated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n# Food Log — {_today()}\n\n"

    if USE_GITHUB:
        existing_log = _gh_read(rel_log)
        _gh_write(rel_log, (existing_log or header) + entry, f"supplement: {name}")
        existing_sup = _gh_read(rel_sup)
        if existing_sup:
            _gh_append(rel_sup, f"- {_today()} {_now()}: {dose} — {notes}\n", f"update supplement: {name}")
        else:
            sup_content = (
                f"---\ntype: entity\ndomain: health\ntags: [supplement]\ncreated: {_today()}\n"
                f"updated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n"
                f"# {name}\n\n## Log\n- {_today()} {_now()}: {dose} — {notes}\n"
            )
            _gh_write(rel_sup, sup_content, f"new supplement: {name}")
    else:
        path = _LOCAL_VAULT / rel_log
        if not path.exists():
            _local_append(path, header)
        _local_append(path, entry)
        sup_path = _LOCAL_VAULT / rel_sup
        if not sup_path.exists():
            _local_append(sup_path, f"---\ntype: entity\ndomain: health\ntags: [supplement]\ncreated: {_today()}\nupdated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n# {name}\n\n## Log\n- {_today()} {_now()}: {dose} — {notes}\n")
        else:
            _local_append(sup_path, f"- {_today()} {_now()}: {dose} — {notes}\n")


def log_workout(exercise: str, details: str):
    rel = f"health/workouts/{_today()}.md"
    entry = f"## {_now()} — {exercise}\n\n{details}\n\n"
    header = f"---\ntype: entity\ndomain: health\ntags: [workout]\ncreated: {_today()}\nupdated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n# Workout — {_today()}\n\n"

    if USE_GITHUB:
        existing = _gh_read(rel)
        _gh_write(rel, (existing or header) + entry, f"workout: {exercise}")
    else:
        path = _LOCAL_VAULT / rel
        if not path.exists():
            _local_append(path, header)
        _local_append(path, entry)


def log_blood_test(analysis: str):
    rel = f"health/blood-tests/{_today()}.md"
    content = (
        f"---\ntype: entity\ndomain: health\ntags: [blood-test]\ncreated: {_today()}\n"
        f"updated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n"
        f"# Blood Test — {_today()}\n\n{analysis}\n"
    )
    if USE_GITHUB:
        existing = _gh_read(rel)
        _gh_write(rel, (existing or "") + content, "blood test results")
    else:
        _local_append(_LOCAL_VAULT / rel, content)


def log_goal(goal: str):
    rel = f"goals/daily/{_today()}.md"
    entry = f"- [ ] {_now()} — {goal}\n"
    header = f"---\ntype: goal\ndomain: goals\ntags: [daily]\ncreated: {_today()}\nupdated: {_today()}\nstatus: active\nsources: [telegram-bot]\n---\n\n# Daily Goals — {_today()}\n\n"
    if USE_GITHUB:
        existing = _gh_read(rel)
        _gh_write(rel, (existing or header) + entry, f"goal: {goal}")
    else:
        path = _LOCAL_VAULT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            _local_append(path, header)
        _local_append(path, entry)


def get_active_goals() -> str:
    if USE_GITHUB:
        try:
            contents = _repo.get_contents("goals/active")
            pages = [c.name.replace("-", " ").replace(".md", "").title() for c in contents if c.name.endswith(".md")]
            return "\n".join(f"• {p}" for p in pages) if pages else "No active goals yet."
        except GithubException:
            return "No active goals found."
    else:
        goals_dir = _LOCAL_VAULT / "goals" / "active"
        if not goals_dir.exists():
            return "No active goals found."
        pages = list(goals_dir.glob("*.md"))
        return "\n".join(f"• {p.stem.replace('-', ' ').title()}" for p in pages) if pages else "No active goals yet."


def get_health_overview() -> str:
    if USE_GITHUB:
        text = _gh_read("health/_overview.md") or "Health overview not found."
    else:
        path = _LOCAL_VAULT / "health" / "_overview.md"
        text = _local_read(path) or "Health overview not found."

    if text.startswith("---"):
        end = text.find("---", 3)
        text = text[end + 3:].strip()
    return text[:1500]
