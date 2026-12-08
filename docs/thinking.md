# Thinking: every flow shows its steps

Every data flow through the brain shows how it is being processed, step by step, while it runs: what the brain is doing, what it decided and why. You see it in the terminal, any AI that calls the brain's tools sees it (and can show it to you), and the dashboard follows it live.

A flow is one run of one command. Capture, submit through G1, check, turn, weekly, assign, assigned, report, the knowledge graph (`kg build`, `kg ask`, `kg remember`, `kg suggest`, `kg drive`), search, index, read, cite-check, where, the Claude Code hooks and migrate are all flows. `brain dashboard` and `brain thinking` are not: one is long-running, the other only reads the log.

## Gates and lanes

A step that belongs to a trust gate or a lane carries it as a tag, shown after the step as `⟨G1 · inbox⟩`:

| Tag | Values | Means |
| --- | --- | --- |
| `gate` | `G1`, `G2`, `G3`, `G4` | the step applies that trust gate ([trust-gates.md](trust-gates.md)) |
| `lane` | `inbox`, `action`, `knowledge`, `files` | the step writes to or reads from the Inbox or that lane ([flow.md](flow.md)) |

- `submit` goes through G1 (record, grade, reach), then shows G2, G3 and G4 one by one, each passed or where the item stops, and ends in the Inbox. A grade C3, for example, passes G2 (literature) and stops before G3 and G4.
- `capture` never carries a gate: the owner's words skip G1. It ends in the Inbox.
- `check` always shows one step per gate and per lane, with what it holds and what was found there, also on a clean vault: `Gate G2 — 4 graded literature note(s): source A–C, an archived copy · 0 error(s), 0 warning(s)`. Rule families map to them as G1→G1 and inbox; G2, G3, G4→their gate and knowledge; KN, VD, KG→knowledge; AC, EX, AS→action; JD→files. FM and VR belong to neither and get a step of their own when they find something.
- `weekly` measures the Inbox, G1, the action lane and the knowledge lane; `assign`, `assigned` and `report` work in the action lane; `kg …` and the hooks in the knowledge lane; `where` and `kg drive` in the files lane; `search` and `read` in the lane of what they found.

## Watch it in the terminal

```sh
bin/brain --think submit research/printer-price.md
```

```text
◆ brain is thinking · submit
   1 ▸ Open the submitted item — printer-price.md
   2 ▸ Read the source record — 5 front matter fields
   3 ▸ G1 · check the required fields — all 5 present: source, retrieved, archived, grade, verification
   4 ▸ G1 · read the Admiralty grade — grade D3: source D can only reach fleeting: labelled unverified until it is checked
   5 ▸ Decide how far it may go — max_reach fleeting (fleeting (unverified))
   6 ! Label it — unverified: a lead to check, not a fact
   7 ▸ Save the item — 00-Inbox/agent/20261208-152204-printer-price.md, with max_reach and submitted added
   8 ▸ Point the Inbox at it — one line in 00-Inbox/Inbox.md; the owner clarifies it later
G1 passed: Printer price · grade D3 · may go up to fleeting (unverified).
  ✓ submit done · 8 steps · 3 ms · G1 passed · grade D3 · up to fleeting (unverified)
```

`--think` goes before or after the command name. The steps go to stderr; stdout is the command's own output, unchanged. Each step has a mark: `▸` done, `·` a rule the brain applied without acting, `!` a warning, `✗` where the flow stopped.

Other ways to turn it on:

| How | Scope |
| --- | --- |
| `brain --think …` | one command |
| `BRAIN_THINK=1` | every command in this shell |
| `[thinking] show = true` in `brain.toml` | every command in this brain |
| `BRAIN_THINK=0` | never, whatever the flag or the configuration say |

## Replay it

Every finished flow, shown or not, is kept in the thinking log. `brain thinking` replays it:

```sh
bin/brain thinking                  # the last 10 flows, with their steps
bin/brain thinking --flow submit    # only one flow
bin/brain thinking --follow         # keep printing flows as they finish: watch an agent work
bin/brain thinking --json --last 50
bin/brain thinking --gate G1        # only flows that went through G1, and only their steps there
bin/brain thinking --lane knowledge # only flows that wrote to or read the knowledge lane
```

The log lives outside the brain, in your state folder: `BRAIN_STATE_DIR` when set, else `$XDG_STATE_HOME/brain` or `~/.local/state/brain`, on Windows `%LOCALAPPDATA%\brain`; one file per brain, `thinking/<brain folder>-<hash>.jsonl`. So a command that only reads, such as `brain check`, still writes nothing to the brain, and the log is never committed. `[thinking] log_file` puts it elsewhere (a relative path is under the brain folder, e.g. `.brain/thinking.jsonl`, which git already ignores); `log = false` keeps no log. The log keeps the newest `log_max_events` flows.

## What an AI sees

Through the shared agent tools (`tools/brain/agent_tools.py`) and the MCP server, every tool result carries the brain's thinking:

- **Live:** when the client sends a `progressToken` with `tools/call`, each step arrives as an MCP `notifications/progress` message while the tool runs, so the client shows the brain thinking before the result is back.
- **In the result:** the result's first content part is the command's output, as before; a second part is a `<brain-thinking>` block with the steps in order. The server's instructions ask the agent to show these steps to you.

```text
<brain-thinking>
How the brain processed this call (capture), step by step. Show these steps to the owner as the brain's thinking.
1. ▸ Read the words — 4 words, spaces collapsed; the words are kept verbatim
2. ▸ Note where it came from — channel telegram
3. · Choose the gate — the owner's own words skip G1: only facts an agent brings in need a source record
4. · Hold the two questions — not now: everything goes to the one Inbox first, the owner clarifies later
5. ▸ Write to the Inbox — one dated line appended to 00-Inbox/Inbox.md
✓ capture done · 2 ms · captured to the Inbox
</brain-thinking>
```

The agent tools run each command with `BRAIN_THINK=agent`: the steps come as JSON lines on stderr and are taken out of the output. `[thinking] agents = false` in a brain, or `brain_mcp.py --no-think`, turns this off; an adapter calling `agent_tools.call(…)` gets it with `think=True`, or the events apart with `agent_tools.call_full(…)`.

## On the dashboard

`brain dashboard` has a **Flow map**: the Inbox, gates G1 to G4 and the three lanes, drawn as in [flow.md](flow.md). A box glows, and the arrows between two glowing boxes move, while a flow goes through it (its last step there is at most 20 seconds old). Each box gives its steps in the last 24 hours, with an amber or red border when some of them warned or failed; hovering it shows its last step. A line under the map names the last gate or lane data went through.

Below it, a **Thinking** panel: the newest flows, by you or an agent, newest first, each with its steps. The page asks `/api/thinking` every 2 seconds, so a flow appears a moment after it finishes and the newest one opens by itself. The panel only reads the log; the dashboard stays read-only.

## What a step may say

A step says what the brain decided, never what a note says: counts, paths in the vault, grades and what they allow, levels, rule codes and how many findings each raised, the reason for a decision. The owner's words, a captured line, a note's text, a search query and a task's text are never copied into a step. Every value is cut to `max_value_chars` and loses control characters, as findings do (TM-02), and the `<brain-thinking>` block cannot be closed from inside. A step that cannot be shown or logged never fails the command.

## Settings

```toml
[thinking]
show = false              # show the steps on stderr for every command
log = true                # keep each finished flow in the log
log_file = ""             # empty: the state folder, outside the brain
log_max_events = 2000     # flows kept
max_value_chars = 60      # a value in a step is cut to this length
replay_runs = 10          # flows brain thinking shows by default
agents = true             # agent tools and the MCP server hand the steps to the agent
```

The steps of each flow are written where the flow does its work: `intake.capture` and `intake.submit` (G1, with `gates.explain` giving the reason for a reach), `assistant.assign` and `assistant.report`, and each command in `cli.py`. `thinking.step(title, detail, status)` records a step of the flow that is running and does nothing outside a flow, so the modules stay usable on their own. Design: [architecture.md](architecture.md), ADR-31.
