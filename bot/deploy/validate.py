"""Comprueba que un proyecto extraído cumple las reglas de Telegram Serverless antes de subirlo.

Devuelve una lista de avisos: level = 'error' (no se puede publicar) | 'warn' (se puede, pero conviene mirarlo).
Cada aviso lleva un código (para traducirlo) y datos; también un texto en inglés para devolvérselo a la IA.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SDK_MODULES = {"sdk", "sdk/db", "sdk/api", "sdk/fetch", "sdk/tasks"}
ENDPOINT_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SCHEDULE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
API_LOOP_RE = re.compile(r"\b(?:for|while)\s*\([^)]*\)\s*\{[^{}]*\bapi\.\w+\s*\(|\.forEach\s*\([^)]*=>\s*\{?[^{}]*\bapi\.\w+\s*\(", re.S)
CRON_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]   # minuto, hora, día del mes, mes, día de la semana
CRON_NAMES = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10,
              "NOV": 11, "DEC": 12, "SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6}
TIMER_RE = re.compile(r"\b(?:setTimeout|setInterval)\s*\(")
# Si el servidor no nos da la lista, se usa esta (CLI 0.2.0, 17-11-2026; sin cambios en 0.3.0).
DEFAULT_HANDLERS = [
    "message", "edited_message", "stopped_message_generation", "channel_post", "edited_channel_post",
    "business_connection", "business_message", "edited_business_message", "deleted_business_messages",
    "inline_query", "chosen_inline_result", "callback_query", "widget_query", "shared_widget_query",
    "guest_message", "shipping_query", "pre_checkout_query", "purchased_paid_media", "subscription",
    "message_reaction", "message_reaction_count", "poll", "poll_answer", "my_chat_member", "chat_member",
    "chat_join_request", "chat_boost", "removed_chat_boost", "managed_bot",
]
STATIC_EXT = {
    ".html", ".htm", ".css", ".js", ".mjs", ".json", ".map", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".avif", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".txt", ".xml", ".webmanifest", ".wasm", ".mp3", ".mp4",
    ".webm", ".ogg", ".wav", ".pdf", ".csv", ".md",
}
IMPORT_RE = re.compile(
    r"""(?:^|[;\s])(?:import\s+(?:[\w*{}\s,$]+\s+from\s+)?|export\s+(?:\*|\{[^}]*\})\s+from\s+)(['"])([^'"]+)\1""",
    re.M,
)
DYNAMIC_IMPORT_RE = re.compile(r"""\bimport\s*\(""")
REQUIRE_RE = re.compile(r"""\brequire\s*\(\s*['"]""")
FK_RE = re.compile(r"""\.references\s*\(|\bforeignKey\s*\(""")


@dataclass
class Issue:
    level: str          # error | warn
    code: str
    file: str = ""
    detail: str = ""
    hint_en: str = ""   # explicación en inglés para pegársela a la IA
    line: int = 0       # línea (1-based) donde ocurre, si se sabe


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)   # módulos que se subirán (tgcloud/…)
    static_dir: str | None = None
    static_files: int = 0
    config: dict = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warn"]

    def add(self, level, code, file="", detail="", hint_en="", line=0):
        self.issues.append(Issue(level, code, file, detail, hint_en, line))

    def for_ai(self, root: Path | str | None = None, max_chars: int = 3400) -> str:
        """Lista de problemas en inglés, lista para pegarla en el chat de la IA.

        Con `root`, cada problema con línea conocida lleva el fragmento de código alrededor (y la lista termina con la
        instrucción de devolver solo los archivos afectados, en un ZIP parcial).
        """
        lines = ["Builder Hub could not deploy the project. Fix these problems:"]
        files = []
        for i in self.errors + self.warnings:
            where = f" ({i.file}{':' + str(i.line) if i.line else ''})" if i.file else ""
            lines.append(f"- [{i.level.upper()}]{where} {i.hint_en or i.code}{(': ' + i.detail) if i.detail else ''}")
            if i.file and i.file not in files and i.level == "error":
                files.append(i.file)
            if root and i.file and i.line and i.level == "error":
                snip = snippet(Path(root), i.file, i.line)
                if snip:
                    lines.append(snip)
        if files:
            lines.append("")
            lines.append("Change ONLY the files above (" + ", ".join(files[:8]) + ") and keep everything else exactly as it is. "
                         "Send me a ZIP that contains only the changed files (same paths) plus builderhub.json with "
                         '"partial": true, "version" raised, and CHANGELOG.md with a new block on top.')
        else:
            lines.append("")
            lines.append("Send me a new ZIP with these problems fixed.")
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[:max_chars].rsplit("\n", 1)[0] + "\n…"


def snippet(root: Path, rel: str, line: int, around: int = 2) -> str:
    """Las líneas alrededor de `line` (marcada con >), para enseñar dónde está el fallo."""
    try:
        src = (root / rel).read_text("utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    if not 1 <= line <= len(src):
        return ""
    a, b = max(1, line - around), min(len(src), line + around)
    out = [f"    {'>' if n == line else ' '}{n:>4} | {src[n - 1][:110]}" for n in range(a, b + 1)]
    return "\n".join(out)


def find_line(src: str, needle: str) -> int:
    """Primera línea (1-based) que contiene `needle`; 0 si no está."""
    for n, text in enumerate(src.splitlines(), 1):
        if needle in text:
            return n
    return 0


def re_line(src: str, pattern: re.Pattern) -> int:
    m = pattern.search(src)
    return src.count("\n", 0, m.start()) + 1 if m else 0


def strip_jsonc(text: str) -> str:
    """Quita comentarios // y /* */ (fuera de cadenas) y comas finales de un JSONC."""
    out, i, n, in_str, quote = [], 0, len(text), False, ""
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                in_str = False
            i += 1
            continue
        if ch in "\"'":
            in_str, quote = True, ch
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def read_config(root: Path, report: Report) -> dict:
    for name in ("tgcloud.jsonc", "tgcloud.json"):
        p = root / name
        if p.exists():
            try:
                cfg = json.loads(strip_jsonc(p.read_text("utf-8")) if name.endswith("c") else p.read_text("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                report.add("error", "config_bad", name, str(exc)[:120], f"{name} is not valid JSON/JSONC")
                return {}
            if not isinstance(cfg, dict):
                report.add("error", "config_bad", name, "", f"{name} must be a JSON object")
                return {}
            if (root / "tgcloud.jsonc").exists() and (root / "tgcloud.json").exists():
                report.add("error", "config_both", "", "", "Use tgcloud.jsonc OR tgcloud.json, not both")
            return cfg
    return {}


def _static_source(cfg: dict) -> str | None:
    st = cfg.get("static")
    if isinstance(st, str):
        return st
    if isinstance(st, dict) and isinstance(st.get("source"), str):
        return st["source"]
    return None


def _node_check(files: list[Path], node: str = "node") -> list[tuple[Path, str, int]]:
    """`node --check` de cada módulo como ESM (se copia con extensión .mjs)."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            dst = Path(tmp) / "m.mjs"
            dst.write_bytes(f.read_bytes())
            try:
                r = subprocess.run([node, "--check", str(dst)], capture_output=True, text=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired) as exc:
                bad.append((f, f"no se pudo comprobar: {exc}", 0))
                continue
            if r.returncode != 0:
                m = re.search(r"m\.mjs:(\d+)", r.stderr or "")
                msg = "\n".join(line for line in (r.stderr or "").splitlines()
                                if line.strip() and not line.startswith("Node.js") and str(dst) not in line
                                and not line.lstrip().startswith("at "))
                bad.append((f, msg.strip()[:600], int(m.group(1)) if m else 0))
    return bad


def _cron_value(tok: str, lo: int, hi: int) -> bool:
    tok = tok.upper()
    v = CRON_NAMES.get(tok) if tok in CRON_NAMES else (int(tok) if tok.isdigit() else None)
    return v is not None and lo <= v <= hi


def _cron_num(tok: str) -> int:
    tok = tok.upper()
    return CRON_NAMES[tok] if tok in CRON_NAMES else int(tok)


def cron_problem(expr: str) -> str:
    """'' si el cron es válido (5 campos, UTC, sin macros ni segundos); si no, qué falla."""
    fields = expr.split()
    if len(fields) != 5:
        return "needs exactly 5 fields (minute hour day-of-month month day-of-week); no seconds field and no @daily-style macros"
    for tok_list, (lo, hi) in zip(fields, CRON_RANGES):
        for part in tok_list.split(","):
            base, _, step = part.partition("/")
            if step and not (step.isdigit() and int(step) > 0):
                return f"bad step in '{part}'"
            if base == "*":
                continue
            ends = base.split("-") if "-" in base else [base]
            if len(ends) > 2:
                return f"bad range '{part}'"
            for end in ends:
                if not _cron_value(end, lo, hi):
                    return f"'{end}' is out of range or unknown in '{part}'"
            if len(ends) == 2 and _cron_num(ends[0]) > _cron_num(ends[1]):
                return f"inverted range '{part}'"
    dom, mon = fields[2], fields[3]
    if dom.isdigit() and mon.isdigit() and int(dom) > (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[int(mon) - 1]:
        return f"day {dom} never exists in month {mon}"
    return ""


def _check_schedules(cfg: dict, tasks: set[str], report: Report) -> None:
    sch = cfg.get("schedules")
    if sch is None:
        return
    if not isinstance(sch, dict):
        report.add("error", "schedules_bad", "tgcloud.jsonc", "", '"schedules" must be an object: { "name": { "task": "…", "cron": "…" } }')
        return
    for name, d in sch.items():
        f = "tgcloud.jsonc"
        if not SCHEDULE_NAME.match(str(name)):
            report.add("error", "schedule_name", f, str(name), "Schedule names are 1-64 characters: letters, digits, _ and -")
        if not isinstance(d, dict):
            report.add("error", "schedule_bad", f, str(name), f"Schedule '{name}' must be an object with task and cron")
            continue
        task = d.get("task")
        if not isinstance(task, str) or task not in tasks:
            report.add("error", "schedule_task", f, f"{name} → {task}", f"Schedule '{name}' points to task '{task}', but tgcloud/tasks/{task}.js does not exist")
        cron = d.get("cron")
        bad = cron_problem(cron) if isinstance(cron, str) else "is missing"
        if bad:
            report.add("error", "schedule_cron", f, f"{name}: {bad}", f"Schedule '{name}' has an invalid cron ({bad}). Cron is 5 fields and always UTC")
        if "input" in d and not isinstance(d["input"], dict):
            report.add("error", "schedule_input", f, str(name), f"Schedule '{name}': input must be a JSON object")
        if "enabled" in d and not isinstance(d["enabled"], bool):
            report.add("error", "schedule_enabled", f, str(name), f"Schedule '{name}': enabled must be true or false")


def validate(root: str | Path, handlers_allowed: list[str] | None = None, *, node: str = "node",
             check_syntax: bool = True) -> Report:
    root = Path(root)
    report = Report()
    handlers_allowed = handlers_allowed or DEFAULT_HANDLERS
    tg = root / "tgcloud"
    cfg = read_config(root, report)
    report.config = cfg

    if not tg.is_dir():
        hint = "The ZIP must contain a tgcloud/ folder with handlers/, endpoints/, lib/ and schema.js"
        if (root / "handlers").is_dir() or (root / "schema.js").exists():
            report.add("error", "old_layout", "", "", hint + " (move handlers/, lib/ and schema.js inside tgcloud/)")
        else:
            report.add("error", "no_tgcloud", "", "", hint)
        return report

    js_files: list[Path] = []
    for p in sorted(tg.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(root).as_posix()
        inner = p.relative_to(tg).parts
        if p.suffix != ".js":
            report.add("warn", "not_js", rel, "", "Only .js files inside tgcloud/ are deployed; this file is ignored")
            continue
        top = inner[0]
        if len(inner) == 1:
            if inner[0] != "schema.js":
                report.add("error", "stray_js", rel, "", "Only schema.js may live directly in tgcloud/; move this file to lib/, handlers/ or endpoints/")
                continue
        elif top == "handlers":
            if len(inner) > 2:
                report.add("error", "handlers_nested", rel, "", "handlers/ must be flat (no subfolders)")
                continue
            name = p.stem
            if name not in handlers_allowed:
                report.add("error", "handler_name", rel, name,
                           f"handlers/{name}.js is not a Telegram update type. Valid names: {', '.join(handlers_allowed)}")
                continue
            if not p.read_text("utf-8", errors="replace").strip():
                report.add("warn", "handler_empty", rel, "", "Empty handler: that update type will be ignored")
        elif top == "endpoints":
            if len(inner) > 2:
                report.add("error", "endpoints_nested", rel, "", "endpoints/ must be flat (no subfolders)")
                continue
            if not ENDPOINT_NAME.match(p.stem):
                report.add("error", "endpoint_name", rel, p.stem, "Endpoint names must be like JavaScript identifiers (letters, digits, _), not starting with a digit")
                continue
        elif top == "tasks":
            if len(inner) > 2:
                report.add("error", "tasks_nested", rel, "", "tasks/ must be flat (no subfolders)")
                continue
            if not ENDPOINT_NAME.match(p.stem):
                report.add("error", "task_name", rel, p.stem, "Task names must be like JavaScript identifiers (letters, digits, _), not starting with a digit")
                continue
        elif top != "lib":
            report.add("error", "stray_js", rel, "", "Only lib/ (subfolders allowed), handlers/, endpoints/ and tasks/ may contain modules inside tgcloud/")
            continue
        js_files.append(p)
        report.modules.append(rel)

    if not any(m.startswith("tgcloud/handlers/") for m in report.modules) and not any(m.startswith("tgcloud/endpoints/") for m in report.modules):
        report.add("warn", "no_handlers", "", "", "There are no handlers or endpoints: the bot will not react to anything")

    # Importaciones y reglas del entorno
    for p in js_files:
        rel = p.relative_to(root).as_posix()
        src = p.read_text("utf-8", errors="replace")
        for _q, spec in IMPORT_RE.findall(src):
            if spec in SDK_MODULES:
                continue
            if spec.startswith("."):
                if not spec.endswith(".js"):
                    report.add("error", "import_ext", rel, spec, f"Relative import '{spec}' must end in .js", find_line(src, spec))
                    continue
                target = (p.parent / spec).resolve()
                if not str(target).startswith(str(tg.resolve())):
                    report.add("error", "import_outside", rel, spec, f"Import '{spec}' points outside tgcloud/", find_line(src, spec))
                elif not target.exists():
                    report.add("error", "import_missing", rel, spec, f"Import '{spec}' points to a file that does not exist", find_line(src, spec))
            elif spec.startswith("lib/") or spec in ("schema",):
                if not (tg / (spec + ".js")).exists():
                    report.add("error", "import_missing", rel, spec, f"Module '{spec}' does not exist", find_line(src, spec))
            elif spec.startswith("sdk"):
                report.add("error", "import_sdk", rel, spec, f"'{spec}' is not part of the SDK (use sdk, sdk/db, sdk/api, sdk/fetch or sdk/tasks)", find_line(src, spec))
            else:
                report.add("error", "import_npm", rel, spec, f"'{spec}' looks like an npm package: npm packages are not available at runtime", find_line(src, spec))
        if DYNAMIC_IMPORT_RE.search(src):
            report.add("warn", "dynamic_import", rel, "", "Dynamic import() is not documented for Serverless; prefer static imports", re_line(src, DYNAMIC_IMPORT_RE))
        if REQUIRE_RE.search(src):
            report.add("error", "require", rel, "", "require() does not exist: use ES module imports", re_line(src, REQUIRE_RE))
        if TIMER_RE.search(src):
            report.add("warn", "timers", rel, "", "setTimeout/setInterval do not exist at runtime: for \"later\" use tasks.enqueue(name, input, { delay })", re_line(src, TIMER_RE))
        if API_LOOP_RE.search(src):
            report.add("warn", "api_loop", rel, "", "Many sequential api.* calls in one loop can be killed silently (about 20 calls is safe, 160 is a coin flip); split the work into tasks of a few calls each and keep a progress marker in kv", re_line(src, API_LOOP_RE))
        if "process.env" in src:
            report.add("warn", "process_env", rel, "", "process.env does not exist at runtime; store settings in the database", find_line(src, "process.env"))
        if rel == "tgcloud/schema.js" and FK_RE.search(src):
            report.add("error", "foreign_key", rel, "", "Foreign keys are not supported: .references() and foreignKey() throw; use plain integer columns", re_line(src, FK_RE))
        if not re.search(r"\bexport\s+default\b", src) and ("/handlers/" in rel or "/endpoints/" in rel or "/tasks/" in rel):
            report.add("error", "no_default_export", rel, "", "Handlers, endpoints and tasks must have an `export default` function")

    if check_syntax and js_files:
        for f, msg, ln in _node_check(js_files, node=node):
            report.add("error", "syntax", f.relative_to(root).as_posix(), msg, "JavaScript syntax error", ln)

    _check_schedules(cfg, {Path(m).stem for m in report.modules if m.startswith("tgcloud/tasks/")}, report)

    # Mini App (archivos estáticos)
    src = _static_source(cfg)
    if src:
        sd = (root / src).resolve()
        if not str(sd).startswith(str(root.resolve())) or not sd.is_dir():
            report.add("error", "static_missing", "tgcloud.jsonc", src, f"static.source '{src}' must be a folder inside the ZIP with the built Mini App")
        else:
            report.static_dir = src
            files = [f for f in sd.rglob("*") if f.is_file()]
            report.static_files = len(files)
            if not (sd / "index.html").exists():
                report.add("warn", "static_no_index", src, "", "The Mini App folder has no index.html")
            if (sd / "api").exists():
                report.add("error", "static_api", f"{src}/api", "", "/api/ is reserved for endpoints: do not put files there")
            for f in files:
                if f.suffix.lower() not in STATIC_EXT:
                    report.add("warn", "static_ext", f.relative_to(root).as_posix(), "", "Unusual file type in the Mini App folder")
            if (sd / "package.json").exists() or (sd / "src").is_dir() and not (sd / "index.html").exists():
                report.add("warn", "static_unbuilt", src, "", "It looks like source code, not the built Mini App: Serverless does not run your build")
    elif (root / "dist").is_dir() or (root / "webapp").is_dir():
        report.add("warn", "static_unset", "", "", "There is a dist/ or webapp/ folder but tgcloud.jsonc has no \"static\": it will not be published")
    return report
