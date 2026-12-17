"""Exportar proyectos: (1) todas las versiones guardadas y (2) el código publicado ahora en un bot de Telegram.

Todo se arma en la carpeta temporal (tmpfs) y se borra al enviarlo. El resultado se puede mandar a Builder Hub
de nuevo para publicarlo en otro bot: tiene el mismo formato que cualquier proyecto (docs/FORMAT.md).
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

from . import backup
from . import versions as V

PART_LIMIT = 40 * 1024 * 1024       # un archivo enviado por un bot puede pesar hasta 50 MB
LIVE_LIMIT = 45 * 1024 * 1024
MAX_FILES = 3000


def safe_name(name: str, fallback: str = "project") -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", name or "").strip("-.")
    return s[:50] or fallback


class ExportError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code        # empty | too_big | cloud


# ───────────── 1) todas las versiones ─────────────
def _history_md(name: str, vs: list[dict], missing: list[str]) -> str:
    out = [f"# {name} — saved versions", "",
           "Each `NN-<version>.zip` is a complete project: send it to Builder Hub (with the token of ANY of your bots) to publish it.", ""]
    for v in reversed(vs):
        block = V.own_block(v["changelog"] or "", v["label"])
        out.append(f"## {v['label']} (saved {time.strftime('%Y-%m-%d %H:%M', time.localtime(v['created']))})")
        out.append(f"- SHA-256: `{v['sha256']}`")
        if block:
            out.append("")
            out.append(block[0][1])
        out.append("")
    if missing:
        out += ["## Not available", "", "These versions could not be downloaded from Telegram (the copy was deleted or damaged): " + ", ".join(missing), ""]
    return "\n".join(out)


async def export_versions(bot, project: dict, vs: list[dict], work: Path) -> tuple[list[Path], list[str]]:
    """ZIP(s) con todas las versiones guardadas. Devuelve (archivos, versiones no disponibles)."""
    work.mkdir(parents=True, exist_ok=True)
    base = safe_name(project.get("name") or project["app"])
    parts: list[Path] = []
    missing: list[str] = []
    cur: zipfile.ZipFile | None = None
    cur_path: Path | None = None
    included: list[dict] = []

    def open_part():
        nonlocal cur, cur_path
        cur_path = work / f"{base}-versions-{len(parts) + 1}.zip"
        cur = zipfile.ZipFile(cur_path, "w", zipfile.ZIP_STORED)       # los .zip ya van comprimidos

    def close_part():
        nonlocal cur, cur_path
        if cur is not None:
            cur.close()
            parts.append(cur_path)
            cur = cur_path = None

    for v in vs:
        tmp = work / f"dl-{v['id']}.zip"
        try:
            await backup.fetch(bot, v, tmp)
        except backup.BackupError:
            missing.append(v["label"])
            continue
        if cur is None:
            open_part()
        elif cur_path.stat().st_size + tmp.stat().st_size > PART_LIMIT:
            close_part()
            open_part()
        cur.write(tmp, f"{v['seq']:02d}-{safe_name(v['label'], str(v['seq']))}.zip")
        included.append(v)
        tmp.unlink(missing_ok=True)
        cur.fp.flush()
    if cur is None and not included:
        raise ExportError("empty")
    cur.writestr("HISTORY.md", _history_md(project.get("name") or project["app"], vs, missing))
    close_part()
    return parts, missing


# ───────────── 2) el código publicado ahora ─────────────
def _download(url: str, token: str) -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:         # noqa: S310 (host fijo: cloud.telegram.org)
        return r.read()


async def export_live(job, name: str, out_dir: Path) -> Path:
    """Arma un ZIP en formato Builder Hub con lo que tiene publicado el bot (código + Mini App).

    `job` ya hizo connect(): en .tgcloud/ están el snapshot `remote/` de los módulos y static.json con la lista de
    la Mini App; sus archivos se bajan uno a uno de la API de gestión (GET /static/blob/<hash>).
    """
    proj = job.project
    remote = proj / ".tgcloud" / "remote"
    root_name = safe_name(name, job.app)
    stage = out_dir / "stage" / root_name
    shutil.rmtree(out_dir / "stage", ignore_errors=True)
    (stage / "tgcloud").mkdir(parents=True)
    n = 0
    if remote.is_dir():
        for f in remote.rglob("*"):
            if f.is_file():
                dst = stage / "tgcloud" / f.relative_to(remote)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
                n += 1
    schedules = _read_schedules(proj)
    has_web = False
    static = None
    try:
        st = json.loads((proj / ".tgcloud" / "static.json").read_text("utf-8"))
    except (OSError, ValueError):
        st = {}
    manifest = st.get("manifest") or {}
    if manifest:
        total = 0
        for rel, meta in manifest.items():
            if ".." in Path(rel).parts or rel.startswith("/") or n + len(manifest) > MAX_FILES:
                continue
            try:
                data = await asyncio.to_thread(_download, f"https://cloud.telegram.org/{job.app}/manage/static/blob/{meta['hash']}", job._token)
            except Exception as e:  # noqa: BLE001
                raise ExportError("cloud") from e
            total += len(data)
            if total > LIVE_LIMIT:
                raise ExportError("too_big")
            dst = stage / "webapp" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
        has_web = True
        cfg = st.get("config") or {}
        static = {"source": "webapp"}
        if cfg.get("headers"):
            static["headers"] = cfg["headers"]
        for k in ("spa", "immutable", "redirects"):
            if cfg.get(k):
                static[k] = cfg[k]
    cfg_out = {}
    if static is not None:
        cfg_out["static"] = static
    if schedules:
        cfg_out["schedules"] = schedules
    if cfg_out:
        (stage / "tgcloud.jsonc").write_text(json.dumps(cfg_out, indent=2) + "\n", "utf-8")
    if not n and not has_web:
        raise ExportError("empty")
    (stage / "builderhub.json").write_text(json.dumps({"name": name, "version": "1.0"}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (stage / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## 1.0 — {time.strftime('%Y-%m-%d')}\n- Exported from the bot's published state with Builder Hub.\n", "utf-8")
    zp = out_dir / f"{root_name}-export.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((out_dir / "stage").rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(out_dir / "stage").as_posix())
    shutil.rmtree(out_dir / "stage", ignore_errors=True)
    if zp.stat().st_size > LIVE_LIMIT:
        zp.unlink(missing_ok=True)
        raise ExportError("too_big")
    return zp


def _read_schedules(proj: Path) -> dict:
    """Schedules publicados (`.tgcloud/schedules.json`, que escribe `tgcloud fetch`) como bloque de tgcloud.jsonc.

    El formato exacto no está documentado: se aceptan un objeto {nombre: {...}} o una lista de objetos con `name`.
    Lo que no se entienda se ignora (mejor no exportarlo que exportarlo mal).
    """
    try:
        raw = json.loads((proj / ".tgcloud" / "schedules.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(raw, dict) and isinstance(raw.get("schedules"), (dict, list)):
        raw = raw["schedules"]
    items = list(raw.items()) if isinstance(raw, dict) else [(d.get("name"), d) for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []
    out = {}
    for name, d in items:
        if not isinstance(name, str) or not isinstance(d, dict) or not isinstance(d.get("task"), str) or not isinstance(d.get("cron"), str):
            continue
        e = {"task": d["task"], "cron": d["cron"]}
        if isinstance(d.get("input"), dict) and d["input"]:
            e["input"] = d["input"]
        if d.get("enabled") is False:
            e["enabled"] = False
        out[name] = e
    return out


def zip_project(project: Path, name: str, changelog: str, dest: Path) -> Path:
    """ZIP completo del proyecto ya combinado (tgcloud/, Mini App, tgcloud.jsonc, CHANGELOG y builderhub.json sin «partial»)."""
    root = safe_name(name, "project")
    try:
        manifest = json.loads((project / "builderhub.json").read_text("utf-8"))
        manifest = manifest if isinstance(manifest, dict) else {}
    except (OSError, ValueError):
        manifest = {}
    manifest.pop("partial", None)
    manifest.setdefault("name", name)
    files: dict[str, bytes | Path] = {}
    for f in (project / "tgcloud").rglob("*"):
        if f.is_file():
            files[f.relative_to(project).as_posix()] = f
    for cfg in ("tgcloud.jsonc", "tgcloud.json"):
        if (project / cfg).is_file():
            files[cfg] = project / cfg
    try:
        from .deploy.validate import read_config, Report, _static_source
        src = _static_source(read_config(project, Report()))
    except Exception:  # noqa: BLE001
        src = None
    if src and (project / src).is_dir():
        for f in (project / src).rglob("*"):
            if f.is_file():
                files[f.relative_to(project).as_posix()] = f
    files["CHANGELOG.md"] = changelog.encode("utf-8")
    files["builderhub.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, src_ in sorted(files.items()):
            if isinstance(src_, Path):
                z.write(src_, f"{root}/{rel}")
            else:
                z.writestr(f"{root}/{rel}", src_)
    return dest
