# Change log

Versions are x.y.z: x goes up when the main flow changes shape or a migration is needed, y when a mechanism is added without breaking the flow, z for fixes to numbers, labels and wording. The newest version is at the top. Entries before 4.0 use the names of their time; [docs/glossary.md](docs/glossary.md) maps them to the current ones.

## Unreleased

Version 4.6.0, milestones M1 (new rules and task ids) and M2 (docs match the code, the single-platform plugin removed). Mechanisms are added, the flow is unchanged. One thing to do if you used the removed plugin: see Removed.

### Added
- `brain kg import <folder>` (docs/knowledge-graph.md 7.1): copies the skeleton of graphs kept outside the vault (`nodes.jsonl`, `edges.jsonl`, `bridges.jsonl`) into the knowledge graph as kind `external`, trust `system`. A build keeps them and never infers from them; importing again replaces them. `[kg] import_root`, `import_drop_types`, `import_max_label`.
- Nine new rules, all warnings, never errors, each after the older ones (FR-01 to FR-09; DAB 8.4, ADR-22):
  - `G4-01`, `G4-02` (FR-01): a literature or permanent note with `cards` above 0 and a `grade` needs credibility 1–2 and must not be past `valid_until`.
  - `JD-01`, `JD-02` (FR-02): the Johnny Decimal index and the folders agree. The index is read with `drive.jd_entries()`; lines under a "format" heading are examples; the template vault raises nothing (ADR-23).
  - `FM-01` (FR-03): frontmatter that opens with `---` and never closes.
  - `VD-02`, `EX-04` (FR-04): a `valid_until` or an active project's `due` that is not a date.
  - `VR-01` (FR-05): the first number of `version` in `brain.toml` differs from the CLI's. The message says to set the `version` line in `brain.toml`.
  - `AS-03` (FR-10): two next actions with the same id, or an id of digits only.
- `Note:` lines after the result of `brain check` (FR-06, ADR-24): `VR-02` when the second version number differs, and `CK-01`, one line naming the `[checks]` switches that are turned off, so a rule cannot be switched off unseen (TM-01). A note is not a warning and does not change the exit code; `brain turn` and the dashboard do not show it.
- `[checks]` in `defaults.toml` (FR-08): one on/off key per rule, all on by default, and the lists `card_lanes`, `frontmatter_lanes`, `valid_until_lanes`; `[drive] jd_example_headings`; `[johnny_decimal] closed_mark`.
- Task ids (FR-10 to FR-13, ADR-25): `brain assign` adds ` · id:t3fa9` to the line it assigns; `brain assigned` shows it; `brain report` takes an id or a position; the MCP tool `brain_report` takes `id` or `number`. `[assistant] id_key`, `id_prefix`, `id_length`. A task with no id works as before.
- `tests/test_rules.py`, `tests/test_task_ids.py`, `tests/test_golden_45.py` (output equal to 4.5.0's once the id is taken out).

### Added · thinking (ADR-31)
- Every data flow shows its processing steps while it runs ([docs/thinking.md](docs/thinking.md)): what the brain is doing, what it decided and why (G1's reach and its reason, the rules a check ran, the graph walk of a recall, the task a report found…). A step never holds a note's text or the owner's words.
- `brain --think <command>` (or `BRAIN_THINK=1`, or `[thinking] show = true`) shows the steps live on stderr; stdout is unchanged.
- `brain thinking [--last n] [--flow …] [--follow] [--json]` replays the thinking log, kept outside the brain in the user's state folder (`BRAIN_STATE_DIR`, `~/.local/state/brain`, `%LOCALAPPDATA%\brain`).
- Agent tools and the MCP server hand the steps to the agent: live as `notifications/progress` when the client sends a `progressToken`, and as a second content part `<brain-thinking>` in every tool result. `brain_mcp.py --no-think` or `[thinking] agents = false` turns it off.
- The dashboard has a live **Thinking** panel and a **Flow map** of the Inbox, gates G1–G4 and the three lanes that lights the gate or lane data is going through (`/api/thinking`, every 2 seconds).
- Steps carry the trust gate (`G1`–`G4`) and the lane (`inbox`, `action`, `knowledge`, `files`) they belong to. `submit` shows G2, G3 and G4 one by one after G1; `check` always shows one step per gate and per lane, with what it holds and what it found; `brain thinking --gate G1` and `--lane knowledge` filter the log.
- `[thinking]` in `defaults.toml`; `gates.explain()`, `gates.later()`, `checks.coverage()`; `tests/test_thinking.py`.

### Added · milestone M2
- `bin/update_brain.py` reminds, after every run that does not fail (FR-18, ADR-26): the files your brain tracks that the standard once deleted and no longer has (grouped by folder), and the `version` line of `brain.toml` when it differs from the new version. It never edits or deletes anything.
- `tests/test_repo_hygiene.py` (FR-17, NFR-03, ADR-29): the removed platform's word appears only in history files, `docs/migration.md` points nowhere removed, and `tools/brain/`, `bin/` and `integrations/` import only the standard library.
- `tests/test_agent_tools.py`, `tests/test_guard.py`: the shared tools, the guard and the Claude Code hook (they replace the plugin's test).
- `[checks] max_value_chars = 40` (TM-02).
- `brain report --id=<id>` for an id that starts with `-` (BUG-01).
- `docs/architecture.md` section 12.0 says what the retrieval layer is in the code, and ADR-26, ADR-29, ADR-30 are added.

### Changed
- Agent tools (ADR-30, TM-14): every tool declares `writes`, and the MCP `readOnlyHint` is "not `writes`", so `brain_submit` and `brain_report` are no longer labelled read-only. `brain_mcp.py --read-only` keeps its name and tool set and is documented as the suggest level. `brain_submit`'s `file` must resolve to a file inside the brain.
- `brain_check` and `brain_weekly` return their text inside `<brain-data>`, also when `check` exits 1 (TM-02). A value from a note repeated in a finding is cut to 40 characters and loses control characters.
- `brain report` refuses, writing nothing, when more than one open next action carries the id (TM-06, exit code 2).
- CK-01 also names a lane list emptied to `[]` and `[drive] jd_index = ""` (TM-01).
- JD-01, JD-02 and `brain read` no longer stop on a link loop on Python 3.11 (TM-03).
- Docs, `vault/AGENTS.md` and the examples are in line with the code: the label is `@agent`, example paths are generic, and the document describing the architecture matches the rules, settings and tests of 4.6.0.

### Removed
- `integrations/javis/`, its test and the `[assistant.plugin]` settings (FR-14 to FR-16, RK-14). The plugin was an adapter for one agent platform that registered the agent tools and ran its own copy of the write guard on that platform's file tools. Migration: register `integrations/mcp/brain_mcp.py` with that platform as an MCP server instead (see `docs/integrations.md`); remove `[assistant.plugin]` from your `brain.toml` if you set it. The write guard stays for Claude Code only.

### Changed
- `drive.jd_entries()` reads the example headings from `[drive] jd_example_headings` (default `["format"]`, so nothing changes) and each entry now carries its `line`.

### Added · the script library (ADR-21)
- `tools/brain/scripts.py` and `brain script add | save | list | topics | sync | move | graph`: every script an AI generates is saved in `vault/Code/52 Scripts/` (`[paths] scripts`), one topic per Johnny Decimal ID (its JDex line written first), one file per operating system `<name>.<os>.<ext>` for `linux`, `rhel`, `macos` and `windows` (or `any`), and a manifest `<name>.md` with purpose, generated_by, generated_on, the owner's request, `not_applicable` and the Variants table. Topic from `--topic` or keywords (`52.99 unsorted` otherwise); OS from the extension and the commands used.
- `vault/_log/scripts.md`: every variant added, replaced or changed, with its sha256.
- `brain check` rules SC-01 to SC-08: no manifest, bad name or nesting, a required OS without a variant or reason, a topic without its JDex line, a file changed without a record, no purpose or shebang, a command its OS lacks by default (`[scripts.os.<os>] avoid`), still unsorted.
- `brain hook script`: a Claude Code `PostToolUse` hook that files every script the agent writes, anywhere, and tells it which variants are still missing.
- MCP tools `brain_script_save` (safe) and `brain_scripts` (readonly); the MCP instructions and `vault/AGENTS.md` (section "Scripts") ask every agent to save each script, one variant per OS.
- The code graph: `kg` reads every script as a document of kind `script` (in topic, purpose, runs on, calls on <os>, imports, not for), by rules, with trust `system`.
- `[scripts]` in `defaults.toml` (topics with keywords, OS tables with extensions, `avoid` and `detect` lists); `docs/script-library.md`; `docs/research/code-knowledge-graphs.md`, a survey of knowledge graphs for code compared with the brain's; `tests/test_scripts.py`.

## 4.5.0 · 29/11/2026

Search (milestones M1 and M2 of the search round), one command to update a brain from the standard, and a hardened release. Minor version: mechanisms are added, the flow is unchanged; nothing to migrate.

### Added · updating a brain automatically
- `bin/update_brain.py` (standard library) and its PowerShell wrapper `bin/update-brain.ps1`: one command updates a personal brain from the standard.
  - It refuses to start while the paths it replaces hold uncommitted or untracked work.
  - It fetches the `standard` remote and replaces only `docs`, `tools`, `bin`, `tests`, `integrations` and `CHANGELOG.md`, never `vault/` or `brain.toml`. It adds `vault/_eval/questions.md` when missing and `.brain/` to `.gitignore`. `vault/AGENTS.md` changes only with `--update-agents`.
  - It verifies that the CLI prints the new version. With `--tests` it runs the standard's tests on this machine, in a temporary copy of the standard, and puts every replaced path back if anything fails, including files the update added.
  - It then runs `brain check`, `brain index` and `brain eval`.
  - `--mcp claude-desktop,claude-code` registers the MCP server read-only. The Claude Desktop config is merged, other servers are kept, and the old file is saved as `.bak`. Claude Code uses `claude mcp add -s user`.
  - `--commit` makes one commit; `--dry-run` changes nothing.
  - `-RegisterTask` schedules a weekly run in Windows Task Scheduler, logging to `.brain/update.log`.
- CI on Windows parses `update-brain.ps1` and runs it on an older brain: a dry run that changes nothing, then an update that commits.
- `tests/test_update.py`: an update on a 4.3.0 brain, notes and settings untouched, commit, already current, dry run, refusal over uncommitted work, full rollback, tests run outside the brain, Claude Desktop config merge.

### Added · search round, milestone M2 (BR-05, BR-06, BR-09 to BR-11)
- `brain read <path>` and MCP `brain_read` (BR-06): one note with numbered lines, framed as `<brain-data>`. The path is checked in code (`tools/brain/reading.py`): only `.md` notes inside the vault; absolute paths, drive letters, `..` and links that lead out are refused with exit code 4 (BR-05, metric M5 = 0 on 13 escape cases).
- `brain cite-check` and MCP `brain_cite_check` (BR-09, metric M4): every `path:line` or `path:a-b` in a text, bare or in backticks, is checked: the note exists, the line exists, and a quote written after it is within `[read] quote_window` lines (folded, so a quote without diacritics counts). Statuses: ok, missing, refused, bad_line, quote_not_found.
- Two optional ranking signals, off by default: recency (`[search] recency_weight`, BR-10, after Park et al. 2023) and Personalized PageRank over `[[links]]` from the BM25 hits (`graph_weight`, BR-11, after HippoRAG). `brain eval --compare` measures recall@k and MRR with each, so a signal is turned on only where it does not lower recall. The index (version 2) now keeps each note's date and links.
- `docs/mcp-security.md`: the MCP security checklist (BR-05), what the code enforces and what the owner checks when connecting a client.
- `[read]` in `defaults.toml`; `tests/test_reading.py`.

### Added · search round, milestone M1 (BR-01 to BR-04)
- `brain search "<words>"` (`tools/brain/search.py`): BM25 over the sections of the vault's notes, in the standard library (ADR-08). Matching goes through `textnorm.fold`, so diacritics, none or NFD all match; Johnny Decimal numbers such as `51.03` are one word. Skipped: the Inbox, anything starting with `_`, and `[search] exclude`. Each result has `path:line`, lane, grade and the `UNVERIFIED` and `EXPIRED` flags; less trusted notes are flagged, never hidden. A query no section covers well enough (`min_coverage`) gets "not found".
- `brain index [--rebuild]`: the index is derived data in `.brain/search-index.json` (git ignores `.brain/`); only notes whose size or time changed are read again, and search works from memory when the file cannot be written. On 1,000 synthetic notes (4,014 sections), a search takes about 95 ms and a full build about 0.5 s.
- `brain eval`: recall@k and MRR over the owner's questions in `vault/_eval/questions.md`, and how often search said "not found" to a question marked `none`. The same vault gives the same numbers on every run.
- MCP tool `brain_search` (readonly): at most `k` = 8 sections, best first and second best last, within `max_chars`; or "Not found" with the instruction to say so.
- What `brain_recall`, `brain_search` and `brain_where` return to any agent platform is wrapped in `<brain-data>` and marked as data, never instructions; a closing tag inside a note cannot end the frame. `vault/AGENTS.md` and the MCP instructions say so.
- `[search]` in `defaults.toml`; `tests/test_search.py`.

Release hardening, approved 17/11/2026 in the phase 02 review (question 3, option A; risks RK-01, RK-04, RK-06).

### Changed
- `release.yml`: the `docker` job runs in the `release` environment, so a pushed tag publishes nothing until a reviewer approves it (RK-01). The environment and its reviewer are set once in the repository settings.
- `Dockerfile`: the image runs as uid 10001 instead of root, and the base image is pinned by digest (RK-06). On Linux, commands that write into the brain need `--user "$(id -u):$(id -g)"`, as the README already showed; reading commands such as `check` work as before.
- CI and the release check that the image does not run as root.

### Added
- `tools/brain/textnorm.py` (search round, milestone M0): `fold`, `nfc` and `words`, the one place that decides when two texts match. A query matches whether either side is written with diacritics, without them, or decomposed (NFD); `đ` folds to `d`. Display text is never changed. `tests/test_textnorm.py` is the M0 gate.
- `vault/_eval/questions.md`: the empty template for the owner's 30 search questions, in five sections; `brain eval` (M1) will read it. Under `_`, so it is never indexed.

### Fixed
- `brain kg ask` and the `[Brain KG]` hook lines now find an entity typed without diacritics or pasted in NFD form ("thu vien" finds "thư viện"); before, only an exact lower-case match or a shared word with the same marks worked.

### Changed (docs)
- ADR-08 accepted as decided on 17/11/2026: BM25 in the standard library with the index in `.brain/`, all matching through `textnorm.fold`, embeddings optional in a separate local process.

### Not yet done
- Pinning third-party actions to commit SHAs (RK-04): the SHAs have to be looked up from the actions' repositories, which this change could not reach.

## 4.4.0 · 15/11/2026

The dashboard: one read-only page that shows how the brain is running, at a glance. Minor version: a mechanism is added, the flow is unchanged; nothing to migrate.

### Added
- `brain dashboard` (`tools/brain/dashboard.py`, `dashboard.html`, ADR-20, `docs/dashboard.md`): a read-only page on `127.0.0.1:7799`. On top, the brain's four golden signals: traffic (captured, turns by type, next actions done), latency (oldest Inbox item, oldest fleeting note, days since the last Weekly Review), errors (`brain check` errors and warnings, rejected at G1) and saturation (Inbox, fleeting, stale assignments, documents the graph has not read). Below: the rules broken with the command that fixes each, active projects, activity per day, knowledge, the turn log. `GET` only (405 for anything else), no note content, no state, no score or target. `GET /api/state` returns the contract `schema: 1`; `brain dashboard --json` prints it once. Standard library only.
- `[dashboard]` in `defaults.toml` (port, refresh, the Inbox and Weekly Review limits, other brains for the picker); `tests/test_dashboard.py`.

## 4.3.0 · 15/11/2026

The platform root: a brain may name one disk or folder that holds its whole platform, and keep a map of every folder and file there that agents read before they open anything and update after they write. Off by default; no migration.

### Added
- `tools/brain/drive.py`: `brain kg drive` scans `[drive] root` into `vault/_kg/drive.jsonl` (triples with `kind: location`, `trust: system`), re-reading only folders whose mtime changed; folders over `bulk_files` files are one dataset node; JDex locations, git remotes and the vault's notes are attached to their places.
- `brain where "<words>"` and the MCP tools `brain_where`, `brain_map_update`; `brain hook prompt` adds `[Brain Drive]` lines, `brain hook stop` updates the map.
- `tools/brain/drawing.py`: `brain kg draw <file.html>` draws the map with the knowledge graph.
- `[drive]` in `defaults.toml`, `drive_graph` and `drive_state` in `[paths]`; `vault/AGENTS.md` "Platform root" with four rules for agents; `docs/platform-map.md`; `tests/test_drive.py`.

### Changed
- `kg.documents` returns each note's `path`, so the map can say where a note is stored.

## 4.2.0 · 07/11/2026

A knowledge graph agents read before answering and update after each turn, and an assistant loop that names no platform. Minor version: the flow is unchanged; `brain migrate` moves `@javis` labels to the new default.

### Added
- The knowledge graph: `tools/brain/kgcore.py` (portable, adapted from robert-mcdermott/ai-knowledge-graph, Apache-2.0, see `NOTICE.md`) and `tools/brain/kg.py`. The clarified vault as triples in `vault/_kg/triples.jsonl`, each with source, kind (`note`, `memory`, `inferred`), method and trust (`owner`, `graded`, `unverified`, `agent`); built incrementally from links, tags, fields and short sentences, plus an optional OpenAI-compatible LLM (`[kg]`). The Inbox is never read; an agent's answers are never stored as facts.
- `brain kg build | ask | stats | suggest | export | remember` and `brain hook prompt | stop` (read before, remember after); rule KG-01.
- `tools/brain/agent_tools.py`: one definition of the tools every platform gets, each running the CLI with `BRAIN_ACTOR=agent`.
- `integrations/mcp/brain_mcp.py`: the tools as an MCP server over stdio (standard library, `--root`, `--read-only`), with client configurations; `integrations/claude-code/` with the hook settings.
- Docs: `docs/knowledge-graph.md`, `docs/integrations.md` (agent and automation platforms and how each reaches the brain), `docs/design-suggestions.md`; DAB 4.2 with sections 5.5 and 6.14 and ADR-15 to ADR-19.
- `tests/test_kg.py`: the graph, the hooks, the MCP protocol.

### Changed
- `[assistant]` defaults to `name = "the assistant"`, `label = "@agent"`, `result_channel = "assistant"`; the guard's default tools are Claude Code's, and `guard.block_reason` takes an integration's own `write_tools`.
- `brain assign` is refused when an agent runs it (`BRAIN_ACTOR=agent`).
- Javis OS is an adapter only: `integrations/javis/brain-standard/plugin.py` registers the shared tools and calls the shared guard; the guide moved from `docs/using-with-javis-os.md` to `integrations/javis/README.md`; the Claude Code write guard moved to `integrations/claude-code/write_guard.py`.
- `brain migrate` also converts 4.0 labels (`@javis` → the configured label).

## 4.0.1 · 29/10/2026

Packaging and automation. The brain package, the rules, the commands and the data format are the same as 4.0.0, so there is nothing to migrate.

### Added
- `Dockerfile` and `.dockerignore`: an image, `dfat243/brain_standard`, that runs the CLI without installing Python. It holds only `tools/brain/`; the brain is mounted at run time: `docker run --rm -v "$PWD:/brain" dfat243/brain_standard check`. The build context allow-lists `tools/`, so a vault, notes or keys can never end up in the image.
- `.github/workflows/ci.yml`: on every push to `main` and every pull request, the tests on Linux and Windows with Python 3.11 and the newest 3.x, `brain check` through `bin/brain` and `bin/brain.cmd`, and a build and smoke test of the image (`--version`, `check` on the template brain, nothing but `tools/` inside).
- `.github/workflows/release.yml`: on a `vX.Y.Z` tag, checks that the tag matches `brain.version` and has a CHANGELOG section, runs CI, publishes the image as `X.Y.Z`, `X.Y`, `latest` and `sha-<commit>` for linux/amd64 and linux/arm64, then creates the GitHub Release with the CHANGELOG section as its notes. Needs the repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`.
- Both workflows run only in the Brain_Standard repository, so a personal brain made from this package skips them.

### Changed
- `brain.version` is `4.0.1`. `tests/test_migrate.py` compares the migrated version with the CLI's version instead of a fixed string.
- README: running with Docker. `docs/architecture.md`: a Docker deployment node (7.1, 7.2), CI in the test strategy (8.12), R7 resolved. `docs/getting-started.md` and `docs/migration.md`: the version numbers.

### Fixed
- R7: no CI ran the tests on push.

## 4.0.0 · 22/10/2026

English and modular. The flow, the lanes, the gates and the assistant loop work exactly as in 3.0; every name changes, so this is a major version with a one-time migration. Version 3.0 is the last Vietnamese version and stays in git history.

### Added
- `brain migrate [--dry-run]`: converts a 3.0 brain once: `brain.toml` tables and keys, file and folder names, frontmatter keys and values, and the line formats of the list files. Personal note content is left alone. Safe to run again. See `docs/migration.md`.
- `tools/brain/defaults.toml`: every parameter with its default and a comment, including what used to be hardcoded: paths, file headers, the default channel, turn types, project statuses and required fields, date and link keys, grade alphabets, reach names, the assistant's name, label, levels and result channel, the plugin timeout, and the write guard's protected paths and tools. `brain.toml` now only lists what a brain changes; tables are merged key by key.
- Rule codes in every `brain check` message: G1-01…G3-02, KN-01…03, VD-01, AC-01…03, EX-01…03, AS-01…02.
- `docs/glossary.md`: every term, command, key, rule code and file, with its 3.0 name.
- `docs/migration.md`: the upgrade from 3.0.
- `tests/test_migrate.py` with a 3.0 fixture brain (`tests/fixtures/brain-3.0/`); tests for configuration overrides and the comment-only field fix. 58 tests in all.
- ADR-13 (a package of modules, defaults in TOML) and ADR-14 (English names, chosen for meaning) in the DAB.

### Changed
- Everything in English, named for meaning rather than translated word by word:
  - Commands: `ghi` → `capture` (`--kenh` → `--channel`), `nop` → `submit`, `kiem` → `check`, `giao` → `assign`, `javis` → `assigned` (`--muc` → `--level`), `xong` → `report`; `weekly --ghi` → `weekly --save`; turn types `viec`, `y`, `file`, `xoa` → `task`, `idea`, `file`, `drop`.
  - Gates K1–K4 → G1–G4; the `Bộ não:` footer → `Brain:`; chat prefixes `ghi:`, `hôm nay` → `capture:`, `today`.
  - Configuration tables: `[bo_nao]` → `[brain]`, `[duong_dan]` → `[paths]`, `[lam_ro]` → `[clarify]`, `[nhip]` → `[rhythm]`, `[kiem_duyet]` → `[gates]`, `[thuc_thi]` → `[execution]`, `[javis]` → `[assistant]`.
  - Frontmatter keys: `trang_thai` → `status`, `ket_qua` → `outcome`, `tieu_chi_xong` → `done_when`, `tieu_chi_dung` → `stop_when`, `nguon` → `source`, `ngay_lay` → `retrieved`, `luu_tru` → `archived`, `ma` → `grade`, `cach_kiem` → `verification`, `k1_toi_da` → `max_reach`, and the rest in the glossary.
  - Files: `_mau/phieu-nguon.md` → `_templates/source-record.md`, `_mau-*.md` → `_template-*.md`, `Coding/50 He thong` → `Code/50 System`, `_log/k1.md` → `_log/rejected.md`, `chan_ghi_claude.py` → `claude_write_guard.py`.
  - Docs: `huong-dan` → `getting-started`, `dong-chay` → `flow`, `ba-lan` → `lanes`, `kiem-duyet` → `trust-gates`, `tang-thuc-thi` → `execution-layer`, `dung-voi-ai` → `using-with-ai`, `dung-voi-javis` → `using-with-javis-os`, `kien-truc-he-thong` → `architecture` (DAB 4.0).
  - CLI messages, templates, `vault/AGENTS.md` and the shared rule block.
- `tools/brain.py` → the `tools/brain/` package, run with `python -m brain`: `config`, `notes`, `gates`, `intake`, `checks`, `metrics`, `assistant`, `guard`, `migrate`, `cli`. `bin/brain` and `bin/brain.cmd` set `PYTHONPATH` and run it; still no install step.
- Turn types and assistant levels are validated against the brain's configuration, so a brain can change them.
- Javis plugin 4.0.0: tools `brain_capture`, `brain_submit`, `brain_check`, `brain_turn`, `brain_weekly`, `brain_assigned`, `brain_report`. The hook and the Claude Code hook share `brain.guard` instead of a copy of the rule; the plugin loads each repository's own package, so one Javis process can serve several brains.
- The retrieval layer proposal moves from 3.1 to 4.1, with English table and command names (`brain search`, `--rebuild`).

### Fixed
- R9: a source-record field holding only a comment, such as `archived:   # none yet`, counted as filled and let the item through G1. It now counts as empty.

### Kept
- `archive/2.2.1/` and the test fixture stay in Vietnamese, as historical snapshots.
- No Vietnamese aliases and no translation layer: one language, English.

## 3.0.0 · 21/10/2026

The brain gets an operator. The flow changes shape: Javis holds both ends, **capturing** at the entry and **following up** at the exit; the brain, meaning you, **clarifies** in the middle. The three lanes, I1–I7, K1–K4 and the 2.2 execution layer stay as they were. Version 2.2.1 is snapshotted in `archive/2.2.1/`.

### Added
- The Javis loop in `docs/dong-chay.md`: capture → clarify → assign → follow up → result back to the Inbox.
- The `@javis:<suggest|auto|full>` label on a next action, with `giao YYYY-MM-DD`. The level on the label is the ceiling for what Javis may do.
- CLI: `brain giao "…" <level>` (owner only), `brain javis [--muc]`, `brain xong <n> "result"`. `brain xong` marks the task done and writes a `(javis) Kết quả …` line to the Inbox.
- `brain kiem`: an error when an `@javis` label has no level; a warning when an assigned task is older than `treo_toi_da_ngay` and not done.
- `brain weekly`: Javis tasks open, done in 7 days, and stale.
- A `[javis]` table in `brain.toml`: `nhan`, `treo_toi_da_ngay`.
- `docs/kien-truc-he-thong.md` raised to DAB 3.0, keeping the arc42 layout: requirements, use cases, building blocks, command specifications, deployment, grammar, check rules, configuration, exit codes, threats, tests and risks gained the Javis parts; ADR-10 to ADR-12. DAB 1.1 is kept at `archive/2.2.1/docs/kien-truc-he-thong.md`.
- `docs/kien-truc-he-thong.md` (DAB 1.1, before 3.0): an architecture document in arc42 form, 9 ADRs, 13 risks; a proposed retrieval layer design (SQLite FTS5 + sqlite-vec index, `brain index`, `brain tim`, `brain mcp`), now moved to 3.1.
- `docs/dung-voi-javis.md`: using the brain with Javis OS, with a concept map, the conflicts, step-by-step setup and sample workflows, including follow-up loops per level.
- `integrations/javis/brain-standard/` (plugin 3.0.0): tools `brain_ghi`, `brain_nop`, `brain_kiem`, `brain_turn`, `brain_weekly`, `brain_viec_javis`, `brain_xong` for every engine; a hook stopping the AI from writing permanent notes, `00-Inbox/agent` or templates, and from adding or raising `@javis` labels. `brain_nop` takes the record as text and runs at `suggest`, so a read-only loop can still submit facts through K1.
- `integrations/javis/chan_ghi_claude.py`: a PreToolUse hook for Claude Code with the same guard.
- `archive/`: snapshots of older versions.

### Changed
- `vault/AGENTS.md` and the shared rule block: added the Javis loop rule (rule 8).
- Entry points: your words sent through Javis still skip K1; facts Javis looks up go through K1; `brain xong` results go to the Inbox.
- Daily loop and Weekly Review: added steps to assign tasks and review assignments.
- Chat exports: skip K1 on import, but carry the unverified label and go no further than Fleeting, like grade F6; facts in them that should go further need a source record and K1. `docs/dong-chay.md` used to say exports went through K1, which contradicted how the second-brain core worked.

### Kept
- Permanent notes are written only by you. At every level, Javis never deletes data, skips K1, or closes or stops projects.

## 2.2.1 · 20/10/2026

Docs only. The rules and the CLI behave the same.

### Added
- A "What the brain is for" section in the README: the problems it solves, who it suits, when it doesn't, the principles.
- `docs/dung-voi-ai.md`: using the brain with AI on any platform, with three connection levels, the shared rule block, setup on Claude, ChatGPT, Gemini, local models and agents in the repository, and sample workflows with prompts.
- `docs/huong-dan.md`: a step-by-step guide for newcomers.

### Changed
- `docs/quy-uoc-claude.md` → `docs/dung-voi-ai.md`, rewritten for every platform.
- `vault/CLAUDE.md` → `vault/AGENTS.md`, rewritten for every agent. Copy it to the root as `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` depending on the tool.

## 2.2.0 · 20/10/2026

The execution layer, and no more limits. The brain keeps the coordination; the execution of multi-step projects moves to a board in the repository. The main flow is unchanged.

### Added
- The execution layer: each multi-step project has a board (for example GitHub Projects) in its category's repository, holding the backlog, issues, milestones, deadlines and owners.
- Project files gain `repo`, `board`, `milestone`, `han`, `nguoi` and a `## Quyết định` section.
- The Weekly Review also measures active projects, issues opened and closed on boards, and late milestones. Measure only, never block.
- The `brain` CLI with the commands `ghi`, `nop`, `kiem`, `turn`, `weekly`.

### Changed
- I1: when a task or project is done → also every time a milestone is done.
- I3: open a category when a project gets its first file → open the category, repository and board as soon as a multi-step project is created.
- I6: every error in a log becomes a next action → ordinary bugs become issues on the board; only issues assigned to you, or bugs blocking the whole project, become next actions.
- Waiting For: everything waiting on someone else → only what waits outside a board.
- Files lane: one GitHub repository per category → a repository with a board.

### Removed
- At most 3 active projects, and the "Is there room?" step when creating a project.
- Exactly 1 next action per project.
- At most 20 next actions.
- The `[gioi_han]` table in `brain.toml` and the checks of these limits in `brain turn`.

### Kept
- The daily loop picks at most 3 tasks each morning. This is a rhythm, and never blocks capture.
- Fleeting notes kept at most 7 days; a MOC once a cluster has about 7 notes; at most 10 categories in the 50–59 area.

## 2.1.0 · 01/10/2026

Trust gates. Information an agent brings in must have a source and a trust grade before it becomes a note or a flashcard. The main flow is unchanged.

### Added
- The "agent research" entry point: every fact an agent brings in from the web, papers or APIs, including facts Claude captured on a "ghi:" message.
- Gate K1 before the Inbox, blocking hard: agent items need a source record. Without one they go back to the agent. Ideas you write yourself skip K1.
- Two-axis grading from the Admiralty system: source A–F, information 1–6. Source E or information 5 is rejected and logged to `_log`; source D or F goes no further than Fleeting.
- A 10-step research procedure for agents, based on SIFT and lateral reading.
- Gates K2 (literature needs source A–C and an archived copy), K3 (permanent needs credibility 1–2), K4 (flashcards need credibility 1–2, plus a valid-until date for numbers).
- A monthly recheck of 10 random claims in permanent notes and knowledge maps.
- Link I7 · correction: a wrong claim becomes a task to fix the note, the card or the map node.
- The Weekly Review also measures: % of items without a source record, claims refuted, dead links, items past their valid-until date.

### Changed
- Old trust labels became grades: `web` → B2, `solid` → C2, `verify` → C3.

### Paused
- Reviewing C3 cards until each is rechecked. Cards reaching credibility 1–2 continue; the others leave the deck, and wrong claims go through I7.

## 2.0.0 · 30/09/2026

Inbox → 2 questions → 3 lanes. The main flow changed shape, so this is a major version.

### Added
- The brain becomes code and a CLI in its own repository, holding both code and data.
- Every turn of work with Claude ends with `brain turn`.
- The second question, "Is it worth keeping?", and the Delete exit.
- A 30–45 minute daily loop: pick at most 3 tasks, do at least 1, review 15–20 cards, capture new ideas into the Inbox.
- Fleeting notes (kept at most 7 days), literature notes, and a MOC once a cluster has about 7 notes.
- Six links, I1–I6, between the three lanes.
- Done and stop conditions for every project; the Archive records why a project stopped.
- The message conventions "ghi:", "hôm nay", "weekly", and a "Bộ não:" line at the end of every Claude answer.
- Limits: at most 3 active projects, exactly 1 next action per project, at most 20 next actions (removed in 2.2.0).

### Changed
- Inbox: two places synced by hand → one real place; the cloud Inbox flows one way each week.
- Clarifying: one question, "Is it actionable?" → two questions.
- Areas spawn one project per quarter; Someday is reviewed every week.
- The export routine runs weekly and writes only when there is new data; machine state goes to `_log`.
- Johnny Decimal only for code and files, in the 50–59 area; note names carry no AC.ID.
- Weekly Review: 30 minutes, measuring cards reviewed, tasks done, new notes, and a system-to-content time ratio of 1:3.
- Resources.md became literature notes.

### Removed
- Claude's memory as an entry point, since it only draws from the chats.

### Paused
- The multi-persona agent infrastructure: to be reopened when a project needs real tools or permissions.

## 1.0.0 · 28/09/2026

The starting point. Six steps: entry points → capture → clarify → organise → distil and remember → create. One clarifying question, "Is it actionable?". Three lanes: action (GTD + PARA), knowledge (Zettelkasten + LYT + FSRS), files and code (Johnny Decimal). The Inbox in two places, synced by hand.
