# Brain_Standard · Brain 4.5

A second brain you own: Markdown files in a git repository, a set of rules so everything has its place, and one rule set so any AI can work with it.

**Version 4.5.0** · 29/11/2026 · [Change log](CHANGELOG.md) · [Architecture (DAB)](docs/architecture.md) · [Glossary](docs/glossary.md) · [version 2.2.1](archive/2.2.1/README.md)

**Coming next (unreleased):** the **script library**: every script an AI generates is saved on your disk, filed by topic as Johnny Decimal `52.xx`, and written once per operating system (Linux, Red Hat, macOS, Windows), with a manifest and a sha256 log; a Claude Code hook and the MCP tool `brain_script_save` capture them, `brain check` enforces it, and the scripts enter the knowledge graph as a small code graph ([docs/script-library.md](docs/script-library.md), research: [docs/research/code-knowledge-graphs.md](docs/research/code-knowledge-graphs.md)).

**New in 4.4:** the **dashboard**: `brain dashboard` serves one read-only page on `127.0.0.1` with the brain's four golden signals (traffic, latency, errors, saturation), the rules broken with the command that fixes each, projects, activity and knowledge ([docs/dashboard.md](docs/dashboard.md)). It never writes; no migration.

**New in 4.3:** the **platform root**: a brain may name one disk or folder that holds its whole platform and keep a map of every folder and file there, which agents read before they open anything (`brain where`) and update after they write ([docs/platform-map.md](docs/platform-map.md)). Off by default; no migration.

**New in 4.2:** a **knowledge graph** of the vault that agents read before answering and update after each turn ([docs/knowledge-graph.md](docs/knowledge-graph.md)), and a **platform-neutral assistant**: one set of agent tools served to any platform through an MCP server, with no platform singled out ([docs/integrations.md](docs/integrations.md)). Design suggestions are vetted before they are adopted ([docs/design-suggestions.md](docs/design-suggestions.md)). Upgrading: `brain migrate`, then `brain kg build`.

**New in 4.0:** everything is in English, the CLI is a package of small reusable modules, and every parameter lives in a configuration file. See [docs/migration.md](docs/migration.md).

**New here? Read [Getting started](docs/getting-started.md)**: install, your first day in 30 minutes, the daily and weekly rhythm. To use it with AI, read [Using the brain with AI](docs/using-with-ai.md).

## What the brain is for

Your head is for thinking, not for storing. The brain takes over the storing so your head is free to think. It solves five familiar problems:

| Problem | How the brain handles it |
| --- | --- |
| Tasks, ideas and links scattered everywhere: chats, phone notes, browser tabs, your head | Everything goes into **one Inbox**. Each item answers two questions, then goes to exactly one place. Nothing is forgotten. |
| Reading a lot without remembering, knowledge that never becomes yours | **The knowledge lane**: summarise sources in your own words, distil them into one-idea notes, link the notes, and review with flashcards to remember for longer. |
| Many half-finished projects, no clear next step, no idea when to stop | **The action lane**: every project has an outcome, a done condition and a stop condition; every task is one concrete step. A multi-step project has its own board with milestones and owners. |
| Files, scripts and logs all over the place, impossible to find again | **The files and code lane**: everything has a fixed numeric address, such as `51.03`; notes only need to point at the number. |
| Using AI a lot, but AI forgets between chats, sometimes makes things up, and every platform works differently | The brain is **durable memory that lives with you**, locked to no vendor. **Trust gates** make every fact an AI brings in carry a source and a grade. One rule set works for every AI. |

### Who it suits

- **Long-term self-learners**, studying a language or a field over years: read into literature notes, think into permanent notes, review with flashcards.
- **People running many personal or side projects**: see which projects are moving and which are stalled, and draw lessons when they finish.
- **Researchers who need verified information**: every claim has a source record, a grade, a valid-until date, and a monthly recheck.
- **People working with many AIs**, such as Claude, ChatGPT, Gemini or coding agents: one shared memory, and switching AI loses nothing.

### Not a fit when

- You need a notes space a whole team edits in real time. This brain is designed for one person; teamwork happens on each project's board.
- You don't want to touch git or the command line. The Markdown files still work by hand, but you lose the CLI's checks and turn closing.

### Principles

1. **You own the data.** It is just Markdown and git: open it in any editor, back it up anywhere.
2. **AI is an assistant, not the author.** AI helps clarify, research and draft. Permanent notes, where your thinking lives, are always written by you, in your own words.
3. **Never trust AI unconditionally.** Facts an AI brings in must pass gate G1. The grade decides how far they may go: a passing thought, a source summary, or solid enough to memorise.
4. **Measure, don't forbid.** No limit on projects or tasks. The Weekly Review measures, so you can see for yourself when you are carrying too much.

## Using it with AI

The brain has one shared rule block you can paste into any AI. From then on, the AI works the same way whichever platform you are on:

- Every request goes through the two questions, and every answer ends with a `Brain: …` line saying which lane the item goes to.
- A message starting with `capture:` is only captured; `today` runs the daily loop; `weekly` runs the Weekly Review.
- Facts the AI looked up or inferred carry a grade. The AI never invents a grade.

| Level | What the AI can do | Example platforms |
| --- | --- | --- |
| 1 · Chat | Answer and suggest; you copy into the brain | Claude, ChatGPT, Gemini, local models |
| 2 · Chat with documents | Answer from the notes you give it | Claude or ChatGPT Projects, Gemini Gems |
| 3 · Agent in the repository | Read and write files, run `brain` commands itself | Claude Code, Codex, Gemini CLI, Cursor, GitHub Copilot |
| 4 · Agent with the brain's tools | Call `brain_recall`, `brain_capture`, `brain_submit`, `brain_remember`… from anywhere, through the MCP server | Claude Desktop, Codex, Gemini CLI, Cursor, Kiro, OpenClaw, Hermes Agent, Goose… |

Setup per platform, sample workflows and prompts: [docs/using-with-ai.md](docs/using-with-ai.md). Every agent and automation platform, and how each one reaches the brain: [docs/integrations.md](docs/integrations.md). Adapters: [integrations/mcp/](integrations/mcp/README.md) (any MCP client), [integrations/claude-code/](integrations/claude-code/README.md) (hooks).

## The flow

```mermaid
flowchart TD
  T["Your words: written, spoken, typed"] --> IN["Inbox · the one real place"]
  AG["AI or agent research: web, papers, APIs"] --> G1{{"G1 · source record, grade A–F · 1–6"}}
  G1 -- "passed" --> IN
  G1 -- "source E or credibility 5" --> LOG["_log"]
  JV["Assistant: Telegram, voice"] --> IN
  IN --> Q1{"Is it actionable?"}
  Q1 -- "yes" --> AC["Action lane · GTD + PARA"]
  Q1 -- "no" --> Q2{"Is it worth keeping?"}
  Q2 -- "idea" --> KN["Knowledge lane · Zettelkasten + LYT + FSRS"]
  Q2 -- "file, code" --> FC["Files and code lane · Johnny Decimal"]
  Q2 -- "no" --> X["Delete"]
  AC -- "multi-step project" --> BD["Board in the repository · backlog, milestones, people"]
  AC -- "brain assign" --> JF["The assistant follows up · @agent:level"]
  JF -- "result" --> IN
  AC --> OUT["Output: products, decisions, code"]
  KN --> OUT
  FC --> OUT
```

The three lanes exchange items through 7 links, I1–I7, described in [docs/flow.md](docs/flow.md).

## What's in the package

| Path | What it is |
| --- | --- |
| `docs/getting-started.md` | Step-by-step guide for newcomers |
| `docs/using-with-ai.md` | Using the brain with AI on any platform |
| `docs/flow.md` | The Inbox, the two questions, the three lanes, the 7 links, the assistant loop, the rhythm |
| `docs/lanes.md` | Rules, metrics and warning signs for each lane |
| `docs/trust-gates.md` | Gates G1–G4, Admiralty grades, the source record, the 10 research steps |
| `docs/execution-layer.md` | The execution layer: boards, milestones, owners |
| `docs/architecture.md` | The DAB, the system architecture in arc42 form: modules, runtime, the assistant loop, the knowledge graph, decisions, risks, the retrieval layer design |
| `docs/knowledge-graph.md` | The knowledge graph: read before a turn, remembered after, trust on every fact |
| `docs/thinking.md` | Thinking: every flow shows its processing steps, in the terminal, to any AI through its tools, and live on the dashboard |
| `docs/script-library.md` | The script library: every AI-generated script kept by topic, one file per OS, rules S1–S4 and SC codes |
| `docs/research/code-knowledge-graphs.md` | Survey: knowledge graphs for code (SCIP, Kythe, Glean, CPG, CodeQL, GraphGen4Code, CodexGraph, RepoGraph, LocAgent) compared with the brain's script graph |
| `docs/dashboard.md` | `brain dashboard`: a read-only page on 127.0.0.1 with the brain's four golden signals, the rules broken with the command that fixes each, projects, activity, knowledge |
| `docs/platform-map.md` | The platform root and its map: where everything is, read before the disk, updated after every write (off by default) |
| `docs/integrations.md` | Agent and automation platforms and how each reaches the brain |
| `docs/design-suggestions.md` | Finding design suggestions through the brain and vetting them |
| `docs/glossary.md` | Every term, command, key and rule code, with its 3.0 name |
| `docs/migration.md` | Upgrading a 3.0 or 4.0 brain |
| `vault/` | Folder layout and templates to start a new brain |
| `vault/AGENTS.md` | Rules for agents working in the repository |
| `brain.toml` | The brain's own settings; only what differs from the defaults |
| `tools/brain/` | The `brain` package: `config`, `notes`, `gates`, `intake`, `checks`, `metrics`, `assistant`, `guard`, `kgcore`, `kg`, `agent_tools`, `thinking`, `migrate`, `cli` |
| `tools/brain/defaults.toml` | Every parameter with its default value |
| `bin/brain`, `bin/brain.cmd` | Run the CLI without installing anything |
| `integrations/` | One thin adapter per platform: `mcp/` (MCP server for any client), `claude-code/` (hooks and write guard) |
| `tests/` | Tests for the CLI, the knowledge graph, the integrations and the migration |
| `Dockerfile`, `.dockerignore` | The image that runs the CLI without installing Python; it holds only `tools/brain/` |
| `.github/workflows/` | CI on every push and pull request; publishing on a `vX.Y.Z` tag. Both run only in Brain_Standard itself, never in a brain made from it |
| `archive/` | Snapshots of older versions, from 2.2.1; kept as they were |

## Quick start

You need Python 3.11 or newer and git. The brain holds personal notes, so create a **private** repository from this package. The full steps are in [Getting started](docs/getting-started.md).

```sh
git clone https://github.com/DaveTran243/Brain_Standard.git my-brain
cd my-brain
bin/brain check                                   # Windows: bin\brain.cmd check
bin/brain capture "Read chapter 5 of DDIA"
bin/brain turn idea "captured my first idea"
```

### With Docker instead of Python

The image [`dfat243/brain_standard`](https://hub.docker.com/r/dfat243/brain_standard) runs the same CLI. Your brain stays on your disk: run the image from the brain's folder and mount it.

```sh
cd my-brain
docker run --rm -v "$PWD:/brain" dfat243/brain_standard check
docker run --rm -v "$PWD:/brain" --user "$(id -u):$(id -g)" dfat243/brain_standard capture "Read chapter 5 of DDIA"
```

The image runs as an unprivileged user (uid 10001), not root. On Linux pass `--user` for any command that writes, so new files are owned by you; Docker Desktop on Windows and macOS doesn't need it (in PowerShell write `${PWD}`). The image holds only `tools/brain/`, never a vault. Tags follow the versions: version x.y.z is published as `x.y.z`, `x.y` and `latest` (for 4.5.0: `4.5.0`, `4.5`, `latest`).

## Commands

| Command | What it does |
| --- | --- |
| `brain capture "…" [--channel …]` | Write your words to the Inbox. Your words don't go through G1. |
| `brain submit file.md` | Submit an item an AI or agent brought in through gate G1. Without a full source record it is returned. |
| `brain check` | Check the vault against the rules and gates G1–G3. Each finding starts with its rule code. |
| `brain turn <task\|idea\|file\|drop> "summary"` | Close a turn of work. While the vault has errors the turn does not close. |
| `brain weekly [--save]` | Metrics for the Weekly Review. |
| `brain assign "…" <suggest\|auto\|full>` | Assign a next action to the assistant. Only you run this; it is refused when an agent runs it. |
| `brain assigned [--level …]` | List the tasks assigned to the assistant, filtered by level. |
| `brain report <n> "result"` | The assistant reports an assigned task done; the result goes to the Inbox. |
| `brain kg build \| ask \| stats \| suggest \| export \| remember` | The knowledge graph: build it, read it, see its gaps, fold a turn into it. |
| `brain search "…" [--max n] [--json]` | Find notes by keyword, typed with or without diacritics. Each result gives `path:line`, lane, grade and `UNVERIFIED` / `EXPIRED`. |
| `brain index [--rebuild]` | Bring the search index (`.brain/`, never committed) up to date; `brain search` also does this itself. |
| `brain eval [--k n] [--compare] [--json]` | Measure search on your own questions in `vault/_eval/questions.md`: recall@k and MRR. `--compare` also measures the optional recency and link signals. |
| `brain read <path> [--from n] [--lines n]` | Read one note with numbered lines, to cite as `path:line`. Never outside the vault. |
| `brain cite-check [file] [--text "…"]` | Check every `path:line` citation in an answer: the note, the line, and any quote after it. |
| `brain --think <command>` | Show each processing step of the command as the brain works: what it decided and why. See [docs/thinking.md](docs/thinking.md). |
| `brain thinking [--last n] [--flow …] [--gate G1–G4] [--lane …] [--follow]` | Replay how recent flows were processed, step by step, by you or an agent; only those through one gate or lane. |
| `brain script add <file> \| save \| list \| topics \| sync \| move \| graph` | The script library: save a script by topic and OS, see OS coverage, record hand edits ([docs/script-library.md](docs/script-library.md)). |
| `brain hook prompt\|stop` | Turn hooks for Claude Code: read the graph before, remember after. |
| `bin/update-brain.ps1` · `bin/update_brain.py` | Update your brain from the standard, run its tests on your machine (rolled back if they fail), check, index, connect Claude Desktop and Claude Code, commit; `-RegisterTask` runs it weekly. See docs/getting-started.md, section 11. |
| `brain migrate [--dry-run]` | Convert a 3.0 brain to the 4.0 names, and the assignment labels of older brains to the current label, once. |

## Configuration

Every parameter, from folder paths and thresholds to the assistant's name, label and levels, has a default in `tools/brain/defaults.toml`. Your `brain.toml` lists only what you change:

```toml
[brain]
version = "4.5.0"
vault = "vault"

[clarify]
fleeting_max_days = 10       # keep passing thoughts a little longer

[assistant]
name = "Friday"
label = "@friday"
```

## Core rules

- Everything goes into one Inbox before it is sorted. Each item goes to exactly one lane.
- A permanent note holds one idea, in your own words, and links to at least one older note.
- Every project records its done and stop conditions when it is created. A multi-step project has its own board.
- Facts an AI or agent brings in need a source record and a grade. The grade decides how far they may go.
- Every turn of work ends with `brain turn`.
- The assistant, on any platform, only follows up on tasks you assigned with `@agent:<level>`, never above that level, and sends the result back to the Inbox. It never assigns work to itself.
- Agents read the knowledge graph before answering and fold each turn into it; an agent's own answers never become facts in it.
- Every script an AI generates is saved in the script library, by topic, with one variant per operating system.
- There is no limit on projects or next actions. The Weekly Review measures, so you see for yourself when you are carrying too much.
