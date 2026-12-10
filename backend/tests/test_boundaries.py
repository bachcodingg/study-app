"""Each module imports only what its row in the blueprint allows (section 10).

`app.core` (settings, database, email) and `app.accounts.deps` (who is signed in) are
open to every module. Add a module here before writing it.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

MAY_CALL = {
    "accounts": set(),
    "courses": set(),
    "rehearsal": {"courses", "llm", "checkers"},
    "learner": {"courses"},
    "planner": {"courses", "learner"},
    "assistant": {"rehearsal", "llm"},
    "checkers": set(),
    "llm": set(),
}
OPEN_TO_ALL = ("app.core", "app.accounts.deps")
# Files that wire modules together rather than belong to one.
WIRING = {"main.py", "models.py"}


def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            # "from app.accounts import deps" names app.accounts.deps
            found.update(f"{node.module}.{a.name}" for a in node.names)
    return {name for name in found if name == "app" or name.startswith("app.")}


def test_every_module_is_listed():
    modules = {p.name for p in APP.iterdir() if p.is_dir() and (p / "__init__.py").exists()}
    unknown = modules - set(MAY_CALL) - {"core"}
    assert not unknown, f"add {unknown} to MAY_CALL with what it may import"


def test_modules_import_only_what_they_may():
    wrong = []
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP)
        if len(rel.parts) == 1:
            assert rel.name in WIRING | {"__init__.py"}, f"{rel} belongs in a module"
            continue
        module = rel.parts[0]
        allowed = MAY_CALL.get(module)
        if allowed is None:  # app/core
            allowed_prefixes = ("app.core",)
        else:
            allowed_prefixes = (*OPEN_TO_ALL, f"app.{module}", *(f"app.{m}" for m in allowed))
        for name in _imports(path):
            ok = any(name == p or name.startswith(p + ".") for p in allowed_prefixes)
            if not ok:
                wrong.append(f"{rel} imports {name}")
    assert not wrong, "\n".join(wrong)
