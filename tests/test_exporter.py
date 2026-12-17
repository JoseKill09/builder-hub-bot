import asyncio
import hashlib
import shutil
import zipfile

import pytest

from bot import backup, exporter


def make(tmp_path, name, body):
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("bot/tgcloud/handlers/message.js", body)
    return p


def test_export_versions_bundle_and_missing(tmp_path, monkeypatch):
    srcs = {1: make(tmp_path, "a.zip", "// 1.0"), 2: make(tmp_path, "b.zip", "// 1.1")}
    vs = [{"id": i, "seq": i, "label": lab, "sha256": hashlib.sha256(srcs[i].read_bytes()).hexdigest() if i in srcs else "x",
           "changelog": f"## {lab}\n- change {lab}\n", "created": 0} for i, lab in ((1, "1.0"), (2, "1.1"), (3, "1.2"))]

    async def fake_fetch(bot, version, dest):
        if version["id"] not in srcs:
            raise backup.BackupError("missing")
        shutil.copy(srcs[version["id"]], dest)
        return dest

    monkeypatch.setattr(backup, "fetch", fake_fetch)
    parts, missing = asyncio.run(exporter.export_versions(None, {"name": "Linux ISO Notifier", "app": "app1"}, vs, tmp_path / "w"))
    assert missing == ["1.2"] and len(parts) == 1
    z = zipfile.ZipFile(parts[0])
    assert sorted(z.namelist()) == ["01-1.0.zip", "02-1.1.zip", "HISTORY.md"]
    assert "Not available" in z.read("HISTORY.md").decode()
    inner = zipfile.ZipFile(__import__("io").BytesIO(z.read("02-1.1.zip")))      # cada versión sigue siendo un proyecto completo
    assert "bot/tgcloud/handlers/message.js" in inner.namelist()


def test_export_versions_splits_big_and_fails_when_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, "PART_LIMIT", 600)
    srcs = {i: make(tmp_path, f"{i}.zip", "// " + "x" * 400 + str(i)) for i in (1, 2, 3)}
    vs = [{"id": i, "seq": i, "label": f"1.{i}", "sha256": "s", "changelog": "", "created": 0} for i in srcs]

    async def fake_fetch(bot, version, dest):
        shutil.copy(srcs[version["id"]], dest)

    monkeypatch.setattr(backup, "fetch", fake_fetch)
    parts, _ = asyncio.run(exporter.export_versions(None, {"name": "x", "app": "a"}, vs, tmp_path / "w"))
    assert len(parts) >= 2 and all(p.exists() for p in parts)

    async def none(bot, version, dest):
        raise backup.BackupError("missing")

    monkeypatch.setattr(backup, "fetch", none)
    with pytest.raises(exporter.ExportError):
        asyncio.run(exporter.export_versions(None, {"name": "x", "app": "a"}, vs, tmp_path / "w2"))


def test_safe_name():
    assert exporter.safe_name("Linux ISO Notifier!") == "Linux-ISO-Notifier"
    assert exporter.safe_name("../../etc") == "etc"
    assert exporter.safe_name("") == "project"


def test_read_schedules_formats(tmp_path):
    import json
    from bot.exporter import _read_schedules
    (tmp_path / ".tgcloud").mkdir()
    f = tmp_path / ".tgcloud" / "schedules.json"
    f.write_text(json.dumps({"a": {"task": "t", "cron": "0 6 * * *", "input": {"x": 1}, "enabled": False}, "b": {"nada": 1}}))
    assert _read_schedules(tmp_path) == {"a": {"task": "t", "cron": "0 6 * * *", "input": {"x": 1}, "enabled": False}}
    f.write_text(json.dumps([{"name": "c", "task": "t", "cron": "* * * * *"}]))
    assert _read_schedules(tmp_path) == {"c": {"task": "t", "cron": "* * * * *"}}
    f.write_text("basura")
    assert _read_schedules(tmp_path) == {}
