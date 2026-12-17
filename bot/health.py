"""🩺 Estado de un bot publicado: solo lectura (fetch, webhook, migrate --dry-run y un endpoint temporal que consulta).

Nada se publica ni se cambia. El código del usuario no se ejecuta: solo se leen datos del bot y de la nube.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .deploy import cli as C

HEALTH_JS = """import { api } from 'sdk';
export default async function () {
  const out = {};
  try { const me = await api.getMe(); out.bot = me.username; out.name = me.first_name; } catch (e) { out.meErr = 1; }
  try { const m = await api.getChatMenuButton({}); out.menu = m && m.type; if (m && m.web_app) out.menuUrl = m.web_app.url; } catch (e) { out.menuErr = 1; }
  try { const c = await api.getMyCommands({}); out.commands = c.length; } catch (e) { out.cmdErr = 1; }
  return JSON.stringify(out).replace(/'/g, '’');
}
"""
TABLE_RE = re.compile(r"""export\s+const\s+(\w+)\s*=\s*table\s*\(\s*['"]([^'"]+)['"]""")


def _names(root: Path, sub: str) -> list[str]:
    d = root / sub
    return sorted(p.stem for p in d.glob("*.js")) if d.is_dir() else []


def parse_webhook_full(text: str) -> dict:
    out = C.parse_webhook(text)
    m = re.search(r"pending updates:\s*(\d+)", text)
    out["pending"] = int(m.group(1)) if m else None
    out["out_of_sync"] = "out of sync" in text.lower() or "not in sync" in text.lower()
    return out


async def collect(job) -> dict:
    """Reúne el estado. `job` ya hizo connect() (snapshot del bot en .tgcloud/)."""
    proj = job.project
    remote = proj / ".tgcloud" / "remote"
    info: dict = {"app": job.app, "modules": job.deployed_modules, "revision": job.revision}
    info["handlers"] = _names(remote, "handlers")
    info["endpoints"] = _names(remote, "endpoints")
    info["lib"] = len(list((remote / "lib").rglob("*.js"))) if (remote / "lib").is_dir() else 0
    schema = remote / "schema.js"
    info["tables"] = [name for _, name in TABLE_RE.findall(schema.read_text("utf-8", errors="replace"))] if schema.is_file() else []
    try:
        st = json.loads((proj / ".tgcloud" / "static.json").read_text("utf-8"))
        man = st.get("manifest") or {}
        info["web"] = {"files": len(man), "size": sum(int(v.get("size", 0)) for v in man.values()), "url": f"https://{job.app}.tgcloud.ai/"}
    except (OSError, ValueError):
        info["web"] = None
    w = await job.cli.webhook(str(proj), job._token)
    info["webhook"] = parse_webhook_full(w.out) if w.ok else None
    # Cambios de base de datos pendientes (la nube contra la base de datos real), sin aplicar nada.
    r = await job.cli.run(["migrate", "--dry-run"], str(proj), job._token)
    plan = C.parse_schema_plan(r.out) if r.ok else None
    info["db"] = None if plan is None else {"none": plan.none, "safe": plan.safe, "destructive": plan.destructive,
                                              "manual": plan.manual, "undocumented": plan.undocumented}
    # Botón de menú y datos del bot: un endpoint temporal que solo consulta (no se sube).
    ep = proj / "tgcloud" / "endpoints"
    f = ep / "bhhealth.js"
    try:
        ep.mkdir(parents=True, exist_ok=True)
        f.write_text(HEALTH_JS, encoding="utf-8")
        rr = await job.cli.run_endpoint(str(proj), job._token, "bhhealth")
    finally:
        f.unlink(missing_ok=True)
    live = {}
    if rr.ok:
        m = re.search(r"<\s*'(.*)'\s+\d+ms", rr.out, re.S) or re.search(r"<\s*(\{.*\})\s+\d+ms", rr.out, re.S)
        if m:
            try:
                live = json.loads(m.group(1))
            except ValueError:
                live = {}
    info["live"] = live
    return info
