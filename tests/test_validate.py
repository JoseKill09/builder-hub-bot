import shutil
from pathlib import Path

from bot.deploy.validate import strip_jsonc, validate

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "hello-bot"


def proj(tmp_path, files):
    for name, text in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


def codes(rep, level="error"):
    return sorted(i.code for i in rep.issues if i.level == level)


def test_example_is_valid(tmp_path):
    shutil.copytree(EXAMPLE, tmp_path / "p")
    rep = validate(tmp_path / "p")
    assert rep.errors == [], rep.for_ai()
    assert rep.static_dir == "webapp"
    assert len(rep.modules) == 4


def test_detects_common_mistakes(tmp_path):
    rep = validate(proj(tmp_path, {
        "tgcloud/handlers/mesage.js": "export default async function () {}",
        "tgcloud/handlers/message.js": "import x from 'lodash';\nimport { a } from '../lib/a';\nexport default async () => {}",
        "tgcloud/endpoints/2bad.js": "export default async () => 1",
        "tgcloud/util.js": "export const x = 1",
        "tgcloud/lib/sub/ok.js": "export const y = require('fs')",
        "tgcloud/schema.js": "import { table, integer } from 'sdk/db';\nexport const t = table('t', { u: integer('u').references(() => x) });",
        "tgcloud/endpoints/noDefault.js": "export const z = 1",
    }), check_syntax=False)
    assert codes(rep) == sorted(["handler_name", "import_npm", "import_ext", "endpoint_name", "stray_js", "require",
                                 "foreign_key", "no_default_export"])
    assert "lodash" in rep.for_ai()


def test_syntax_error_is_reported(tmp_path):
    rep = validate(proj(tmp_path, {"tgcloud/handlers/message.js": "export default async function ( {"}))
    assert "syntax" in codes(rep)


def test_old_layout_and_missing(tmp_path):
    rep = validate(proj(tmp_path / "a", {"handlers/message.js": "export default 1"}))
    assert codes(rep) == ["old_layout"]
    rep2 = validate(proj(tmp_path / "b", {"README.md": "hi"}))
    assert codes(rep2) == ["no_tgcloud"]


def test_imports_resolve(tmp_path):
    rep = validate(proj(tmp_path, {
        "tgcloud/lib/a.js": "export const a = 1",
        "tgcloud/handlers/message.js": "import { a } from '../lib/a.js';\nimport { b } from '../lib/b.js';\nimport { db } from 'sdk';\nimport { c } from 'sdk/nope';\nexport default async () => a",
    }), check_syntax=False)
    assert codes(rep) == ["import_missing", "import_sdk"]


def test_static_checks(tmp_path):
    rep = validate(proj(tmp_path, {
        "tgcloud/handlers/message.js": "export default async () => {}",
        "tgcloud.jsonc": '{ /* web */ "static": { "source": "dist", }, }',
        "dist/api/x.json": "{}",
    }), check_syntax=False)
    assert "static_api" in codes(rep)
    assert "static_no_index" in codes(rep, "warn")


def test_jsonc():
    import json
    assert json.loads(strip_jsonc('{"a": "http://x", // c\n "b": [1,2,], /* z */ }')) == {"a": "http://x", "b": [1, 2]}


def test_tasks_and_schedules(tmp_path):
    ok = proj(tmp_path / "ok", {
        "tgcloud/tasks/sendDigest.js": "import { api } from 'sdk';\nexport default async function (input, ctx) { await api.sendMessage({ chat_id: input.chatId, text: 'x' }); }\n",
        "tgcloud/handlers/message.js": "import { tasks } from 'sdk/tasks';\nexport default async function (m) { await tasks.enqueue('sendDigest', { chatId: 1 }, { delay: 60 }); }\n",
        "tgcloud.jsonc": '{ "schedules": { "morning-digest": { "task": "sendDigest", "cron": "0 6 * * MON-FRI" }, "q": { "task": "sendDigest", "cron": "*/15 * * * *", "enabled": false } } }',
    })
    rep = validate(ok, check_syntax=False)
    assert rep.errors == [], rep.for_ai()
    assert "tgcloud/tasks/sendDigest.js" in rep.modules


def test_bad_tasks_and_schedules(tmp_path):
    rep = validate(proj(tmp_path, {
        "tgcloud/tasks/a/b.js": "export default async function () {}",
        "tgcloud/tasks/9bad.js": "export default async function () {}",
        "tgcloud/tasks/noexport.js": "export const x = 1;",
        "tgcloud/tasks/timer.js": "export default async function () { setTimeout(() => {}, 5); }",
        "tgcloud.jsonc": '{ "schedules": { "a": { "task": "missing", "cron": "0 6 * * *" }, "b": { "task": "timer", "cron": "@daily" }, '
                         '"c": { "task": "timer", "cron": "0 0 6 * * *" }, "d": { "task": "timer", "cron": "61 * * * *" }, "bad name": { "task": "timer", "cron": "* * * * *" } } }',
    }), check_syntax=False)
    errs = codes(rep)
    for c in ("tasks_nested", "task_name", "no_default_export", "schedule_task", "schedule_cron", "schedule_name"):
        assert c in errs, (c, errs)
    assert errs.count("schedule_cron") == 3
    assert "timers" in codes(rep, "warn")


def test_cron_strictness_and_name_length():
    from bot.deploy.validate import cron_problem
    for bad in ("0 0 31 2 *", "0 0 30 2 *", "0 0 31 4 *", "* * * * 5-1", "*/0 * * * *", "0 24 * * *", "?"):
        assert cron_problem(bad), bad
    for good in ("59 23 31 12 6", "0 0 29 2 *", "1,5-10/2 * * * *", "0 0 * * 7", "0 0 * * mon-fri", "*/60 * * * *"):
        assert cron_problem(good) == "", good


def test_api_loop_warning(tmp_path):
    rep = validate(proj(tmp_path, {
        "tgcloud/handlers/message.js": "import { api } from 'sdk';\nexport default async function (m) {\n  for (const id of [1,2,3]) { await api.sendMessage({ chat_id: id, text: 'x' }); }\n}\n",
    }), check_syntax=False)
    assert "api_loop" in codes(rep, "warn")


def test_prompts_fit_in_one_message():
    d = Path(__file__).resolve().parents[1] / "prompts"
    for name in ("chat-short.es.md", "chat-short.en.md", "upgrade-short.es.md", "upgrade-short.en.md"):
        assert len(((d / name).read_text("utf-8")).strip()) < 3800, name
    assert "telegram-serverless-handbook" in (d / "upgrade-short.en.md").read_text("utf-8")
    assert not (d / "upgrade-for-builder-hub.md").exists()
