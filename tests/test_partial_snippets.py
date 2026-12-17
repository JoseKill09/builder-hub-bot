import asyncio
import json
import zipfile
from pathlib import Path

from bot import exporter
from bot.deploy import cli as C
from bot.deploy.job import Job
from bot.deploy.validate import validate


def project(tmp_path, files):
    root = tmp_path / "p"
    for rel, body in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body)
    return root


def test_report_has_line_and_snippet(tmp_path):
    root = project(tmp_path, {"tgcloud/handlers/message.js": "import { api } from 'sdk';\nimport x from '../lib/nope.js';\nexport default async function () {}\n"})
    rep = validate(root, ["message"], check_syntax=False)
    issue = [i for i in rep.errors if i.code == "import_missing"][0]
    assert issue.line == 2
    text = rep.for_ai(root)
    assert "(tgcloud/handlers/message.js:2)" in text and ">   2 | import x from '../lib/nope.js';" in text
    assert "ONLY the files above" in text and '"partial": true' in text
    assert len(text) <= 3400


def test_syntax_error_line(tmp_path):
    root = project(tmp_path, {"tgcloud/handlers/message.js": "export default async function () {\n  const a = ;\n}\n"})
    rep = validate(root, ["message"])
    syn = [i for i in rep.errors if i.code == "syntax"]
    assert syn and syn[0].line == 2


class FakeCli:
    def __init__(self):
        self.calls = []
    async def status(self, cwd, token):
        self.calls.append("status")
        return type("R", (), {"ok": True, "out": "Linked\nLocal revision: 3\n"})()
    async def schema_plan(self, cwd, token):
        return type("R", (), {"ok": True, "out": "Schema in sync"})()


def test_partial_zip_keeps_published_modules_and_makes_full_zip(tmp_path):
    job = Job(1, "app111:" + "x" * 30, tmp_path / "w", FakeCli())
    (job.project / ".tgcloud" / "remote" / "handlers").mkdir(parents=True)
    (job.project / ".tgcloud" / "remote" / "lib").mkdir(parents=True)
    (job.project / ".tgcloud" / "remote" / "handlers" / "message.js").write_text("export default async function () { /* old */ }")
    (job.project / ".tgcloud" / "remote" / "lib" / "util.js").write_text("export const a = 1;")
    (job.project / ".tgcloud" / "remote" / "schema.js").write_text("// schema")
    z = tmp_path / "fix.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("bot/tgcloud/handlers/message.js", "export default async function () { /* fixed */ }")
        zf.writestr("bot/builderhub.json", json.dumps({"name": "Bot", "version": "1.0.1", "partial": True}))
        zf.writestr("bot/CHANGELOG.md", "## 1.0.1\n- fix\n")
    plan = asyncio.run(job.load_zip(z, check_syntax=False))
    assert plan.partial and plan.kept == 2 and sorted(plan.kept_files) == ["tgcloud/lib/util.js", "tgcloud/schema.js"]
    assert (job.project / "tgcloud" / "handlers" / "message.js").read_text().count("fixed") == 1     # lo que trae manda
    assert (job.project / "tgcloud" / "lib" / "util.js").exists()
    out = exporter.zip_project(job.project, "Bot", "# Changelog\n\n## 1.0.1\n- fix\n\n## 1.0\n- first\n", tmp_path / "full.zip")
    names = zipfile.ZipFile(out).namelist()
    assert "Bot/tgcloud/lib/util.js" in names and "Bot/tgcloud/schema.js" in names and "Bot/CHANGELOG.md" in names
    manifest = json.loads(zipfile.ZipFile(out).read("Bot/builderhub.json"))
    assert "partial" not in manifest and manifest["version"] == "1.0.1"


def test_make_partial_on_full_zip_and_no_merge_when_not_partial(tmp_path):
    job = Job(1, "app111:" + "x" * 30, tmp_path / "w", FakeCli())
    (job.project / ".tgcloud" / "remote" / "handlers").mkdir(parents=True)
    (job.project / ".tgcloud" / "remote" / "handlers" / "callback_query.js").write_text("export default async function () {}")
    z = tmp_path / "one.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("tgcloud/handlers/message.js", "export default async function () {}")
    plan = asyncio.run(job.load_zip(z, check_syntax=False))
    assert not plan.partial and not (job.project / "tgcloud" / "handlers" / "callback_query.js").exists()
    plan = asyncio.run(job.make_partial())
    assert plan.partial and plan.kept == 1 and (job.project / "tgcloud" / "handlers" / "callback_query.js").exists()


def test_health_parsers():
    from bot import health
    w = health.parse_webhook_full("Webhook:\n  url: https://x\n  allowed updates:  message, callback_query\n  pending updates:  7\n  ✓ in sync with your deployed handlers\n")
    assert w["in_sync"] and w["pending"] == 7 and w["allowed"] == ["message", "callback_query"]
    bad = health.parse_webhook_full("  ⚠ out of sync: handlers changed\n")
    assert bad["out_of_sync"] and not bad["in_sync"]
    assert health.TABLE_RE.findall("export const users = table('users', {})\nexport const x = table(\"hits\", {})") == [("users", "users"), ("x", "hits")]
