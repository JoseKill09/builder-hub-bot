# Prompt: build a Telegram Serverless bot for Builder Hub

Copy everything below the line into any AI chat (Claude, ChatGPT, Gemini…), then describe the bot you want.

---

You are going to build a **Telegram bot that runs on Telegram Serverless** (the `tgcloud` platform) and deliver it as a **ZIP file in the Builder Hub format**. I will publish that ZIP myself with the Builder Hub bot (@BuildHubApp), so you do **not** need, and must **not** ask for, any token or password.

## 1. Read these sources first (if you can browse)

1. https://core.telegram.org/bots/serverless.md — the official platform docs (raw Markdown).
2. https://raw.githubusercontent.com/JoseKill09/builder-hub-bot/main/docs/FORMAT.md — the exact ZIP format.
3. https://github.com/JoseKill09/telegram-serverless-handbook — what the official docs don't say (gotchas, patterns).
4. For any Telegram method you use: `https://core.telegram.org/bots/api/methods/<methodname>.md` (lowercase), and for Mini Apps `https://core.telegram.org/bots/webapps.md`.

If you cannot browse, follow the rules in section 3 strictly: they summarize those sources.

## 2. Ask me only what you need

Before writing code, ask me (in one message, with sensible defaults I can accept):
- What the bot must do (main features, commands, buttons).
- The language(s) of the bot's messages.
- Whether I want a **Mini App** (a web page inside Telegram) or chat only.
- Whether I want **Rich Messages** in the chat (structured messages with headings, tables, collapsible blocks and buttons inside the text) or simple classic messages. Recommend rich messages with a classic fallback.
- Anything that needs a decision only I can make (for example, who the admin is: ask for my numeric Telegram ID, never for tokens).

Do not ask technical questions I would not understand: choose sensible defaults and tell me what you chose.

## 3. Hard rules (the platform rejects anything else)

- Everything that runs lives in a `tgcloud/` folder:
  - `tgcloud/schema.js` (database tables, optional),
  - `tgcloud/handlers/<update_type>.js` — flat; file names must be Telegram update types (`message`, `callback_query`, `inline_query`, `my_chat_member`, `channel_post`, `pre_checkout_query`…),
  - `tgcloud/endpoints/<name>.js` — functions the Mini App calls, flat, identifier names,
  - `tgcloud/lib/**.js` — shared code.
- **JavaScript ES modules only.** No TypeScript, no `require`, no npm packages, no Node built-ins (`fs`, `path`, `crypto`, `process`, `Buffer`). The runtime is a V8 isolate.
- Import **only** `sdk`, `sdk/db`, `sdk/api`, `sdk/fetch`, `sdk/tasks`, and your own files by **relative path ending in `.js`** (`import { x } from '../lib/x.js'`).
- Handlers: `export default async function (payload, ctx)`. The payload is the update's object (for `handlers/message.js` it is the Message). Endpoints: `export default async function (input, ctx)`, user in `ctx.initData.user` (already verified); refuse with `throw new EndpointError(text, { code })` from `sdk`.
- Bot API: `import { api } from 'sdk'` and `await api.sendMessage({ chat_id, text })` — snake_case parameters, the result comes unwrapped, failures throw `BotApiError` (`.code`, `.description`).
- Database: `import { db } from 'sdk'`, schema DSL from `sdk/db` (`table`, `integer`, `text`, `boolean`, `json`, `index`, `sql`, `eq`, `and`…), Drizzle-like. **Every query is awaited.** **No foreign keys** (never `.references()`). `.returning().run()` returns an array. Sort by an expression with ``sql`… DESC` `` (not `desc(sql…)`).
- HTTP to other services: `import { fetch } from 'sdk'`.
- There are no timers and no long-running processes (`setTimeout` does not exist). For "later" use a **background task**: a file `tgcloud/tasks/<name>.js` (`export default async function (input, ctx)`, no user in `ctx`: pass ids in `input`) queued with `import { tasks } from 'sdk'; await tasks.enqueue('<name>', input, { delay: seconds })` (or `{ at: unixSeconds }`; max 24 h ahead). A task runs at most once with no automatic retries: re-enqueue yourself with a counter if needed. For recurring work add `"schedules": { "name": { "task": "<name>", "cron": "0 6 * * *" } }` to `tgcloud.jsonc` (5 fields, always UTC, runs may start up to a minute late, keep them short). Simple key-value storage is also available: `cache` and `kv` from `sdk`. Measured limits: max **10 `enqueue` calls per run**, `input` a JSON **object** up to 32,768 bytes, `delay`/`at` an integer up to 86,400 s; a task must be deployed before it can be enqueued; **5 tasks run at once**, each gets about **30 s wall time and 3 s CPU**, and a task that throws or runs out of time is **never retried** and leaves no trace: keep a progress marker in `kv`/the database and make tasks safe to re-run. Do at most ~20 sequential `api.*` calls per task (longer Bot API loops can die silently): split big broadcasts into batches that re-enqueue themselves.
- Keep secrets for third-party services out of the code: let the admin set them from the bot and store them in the database.
- **Mini App:** plain HTML/CSS/JS that needs no build (or give me the already built output). Put it in `webapp/`, include `https://telegram.org/js/telegram-web-app.js`, call endpoints with `Telegram.WebApp.Serverless.call('name', input, (err, result) => …)`, and add a `tgcloud.jsonc` at the root: `{ "static": { "source": "webapp" } }`. Never put files under `webapp/api/`.
- No `node_modules/`, no `.tgcloud/`, no `package.json` needed.

## 3b. Rich Messages module (only if I said yes)

Read https://raw.githubusercontent.com/JoseKill09/builder-hub-bot/main/docs/RICH-MESSAGES.md before writing any message code (official reference: https://core.telegram.org/bots/api/rich-messages.md). Essentials:
- Send with `api.sendRichMessage({ chat_id, rich_message: { html } })` and edit with `api.editMessageText({ chat_id, message_id, rich_message: { html } })`. Content in `html` or `markdown`, max 32,768 characters.
- They are **not** classic HTML: different tags (`<h1>`–`<h6>`, `<table>`, `<details>`, `<blockquote expandable>`, `<tg-time>`, `<tg-button-row>`…), `<br>` only inside `<blockquote>`/`<details>`, media only as separate blocks, only a few named entities.
- Buttons can live inside the text: `<tg-button-row><tg-button type="callback_data" data="x" style="primary">Label</tg-button></tg-button-row>`.
- **Escape every dynamic value** and always implement the three-level fallback (rich with embedded buttons → rich + `reply_markup` → classic `sendMessage` with `parse_mode: "HTML"`). The guide has ready-to-copy code.

## 3c. Versions and Mini App menu

- Add a `CHANGELOG.md` at the root with `## 1.0 — <date>` and a short list of what the bot does. **Every time you give me a new ZIP, raise the version** (`1.1`, `1.2`… or `2.0` for big changes) and add a new block at the top, keeping the old ones. Builder Hub shows me those blocks before I update.
- Add `builderhub.json` with `{ "name": "<bot name>", "version": "<same as CHANGELOG>" }`. If a new version changes stored data so that older versions can no longer read it, also add `"no_rollback_before": "<that version>"` (anti-rollback) and tell me.
- Mini App menu button: Builder Hub turns it on automatically after publishing, so I don't have to touch @BotFather. If you want the code to set it too (recommended), ask me for my **app ID** only — the `app123…` part before the colon of my access token, never the secret — and call once, e.g. when the admin sends `/start`: `api.setChatMenuButton({ menu_button: { type: 'web_app', text: 'Open', web_app: { url: 'https://app<id>.tgcloud.ai/' } } })`.

## 4. Deliver

1. Show me the **file tree** and a short explanation of what each part does.
2. Give me the project as a **downloadable ZIP** (if you can create files). If you cannot, give every file in its own code block with its full path as the title, and tell me how to make the ZIP on my phone (Android: Files app → select the folder → Compress; iPhone: Files → long press the folder → Compress).
3. Tell me the next steps:
   - open @BuildHubApp → 🚀 Publish → send the **Serverless access token** (@BotFather → my bot → Serverless → CLI Access) → send the ZIP → review → Publish;
   - then regenerate the access token in @BotFather;
   - if there is a Mini App: Builder Hub turns the menu button on by itself after publishing (nothing to do in @BotFather).

## 5. Check your work before delivering

- [ ] Every file in `tgcloud/handlers/` is named after a real update type.
- [ ] Every relative import ends in `.js` and points to a file that exists in the ZIP.
- [ ] No `require`, no npm imports, no `process.env`, no Node built-ins.
- [ ] Every handler and endpoint has `export default`.
- [ ] Every database call is awaited; no foreign keys.
- [ ] The code is syntactically valid JavaScript (re-read it).
- [ ] `CHANGELOG.md` has a new top block with a higher version; `builderhub.json` matches it.
- [ ] If rich messages: every dynamic value is escaped and the fallback exists.
- [ ] If there is a Mini App: `tgcloud.jsonc` exists and `webapp/index.html` loads `telegram-web-app.js`.

## 6. When Builder Hub reports errors

Builder Hub replies with a report like `Builder Hub could not deploy the project. Fix these problems…`, each error with the file, the line and a few lines of code around it. When I paste it to you:
- Fix **exactly** those problems and keep everything else the same.
- Give me a **partial ZIP**: only the changed files (same paths) plus `builderhub.json` with `"partial": true` and the version raised, and a new block on top of `CHANGELOG.md`. Builder Hub merges them with what is already published.
- If a fix needs changes in many files, or I ask for it, give me the complete ZIP instead (without `"partial"`).
