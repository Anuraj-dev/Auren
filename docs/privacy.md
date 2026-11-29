# Privacy

Auren controls your signed-in desktop session. The microphone service and selected model provider
receive data as described below. Auren has no separate telemetry or analytics service.

## What leaves the laptop

| Destination | Data |
|---|---|
| AssemblyAI | Microphone audio while listening, plus up to 100 vocabulary terms drawn from built-ins, your custom words, bookmarks, app names, and project names |
| Claude Code or Codex's model provider | Your transcript or typed request, conversation context, a compact machine profile, personal instructions, routines, and results of tools the model calls |
| Claude Code or Codex's model provider, with memory on | The core of what Auren remembers (`core.md`, up to about 500 tokens) in every conversation, and what `memory_search` returns when the model looks something up (saved facts and redacted past exchanges). A saved secret's value is sent only when the model fetches it with `memory_secret` for a task, such as typing a Wi-Fi password into a page |
| Claude Haiku, for the briefing, with memory and `proactive.briefing` on | One separate request per briefing, outside the conversation, with no tools or MCP servers: the greeting, `core.md`, reminders and open loops due today, herdr job news, and machine problems (a low battery, an update ready, user services that failed). Nothing goes to Codex: when Claude fails or is at its limit, or the brain is on Codex, Auren builds a plain briefing itself and sends nothing. Anything holding a saved secret's value is left out, a job or failed service's name included. Spoken reminders and alerts are written by Auren itself and send nothing |
| Claude Haiku, for the heartbeat, with memory and `proactive.heartbeat` on (off by default) | One separate request every `proactive.heartbeat_minutes` (30) while Auren is free to speak, outside the conversation: the time, `core.md`, the open loops in `loops.md`, the recent job, battery and update events, and the remarks already made today. Nothing goes to Codex: when Claude fails or is at its limit, or the brain is on Codex, that beat is skipped and nothing is said. Anything holding a saved secret's value is left out. No call is made once `proactive.daily_cap` remarks were heard that day |
| Selected model provider, when screen tools are used | Requested screenshots, including visible app and browser content |
| Claude Code's model provider, for the full-access send judge | The last six conversation lines, the proposed message and destination, and a screenshot for a screen-based send |
| GitHub | Release checks and source downloads; authentication uses `GH_TOKEN`, `GITHUB_TOKEN`, or an existing `gh` login when available. Browser setup downloads the Open Browser Use release from github.com/iFurySt/open-browser-use. The phone app asks api.github.com for the latest release when it opens (at most every 6 hours) and downloads its APK from there when you tap Update; these requests carry no account or pairing data |
| Voice model host (Hugging Face) | The Phonon model and voices download during setup or `auren voice-model`; the daemon then loads them from the cache without going online |
| Your paired phone, over Tailscale or the local Wi-Fi (TLS pinned to the PC's certificate) | Auren's state (transcripts, replies, questions), phone turns' replies, and what `send_to_phone` sends (text, links, images, files). Phone audio goes from the phone through the PC to AssemblyAI, like the PC's microphone |

Browser actions use your real logged-in browser through Open Browser Use. Normal site requests,
downloads, and actions therefore use that browser's session. Coding tasks handed to herdr agents
follow those agents' own provider and permission settings.

Speech synthesis runs locally. Audio is streamed from PipeWire to AssemblyAI; the main runtime does
not save microphone recordings.

The machine profile can contain your username, hostname, project paths, installed applications,
aliases, key bindings, open-window titles, and coding-agent context. Common secret patterns are
redacted from profile output. Redaction is not a guarantee that arbitrary tool output, screenshots,
page content, or personal instructions contain no sensitive information.

Provider retention and training policies depend on your accounts and their terms. Auren does not
set a provider-side retention policy.

## Local storage and removal

Paths follow the XDG base directories. These defaults apply unless you override them:

| Path | Stored data |
|---|---|
| `~/.config/auren/` | API key file, settings, vocabulary, instructions, routines, and UI preferences |
| `~/.local/state/auren/history.jsonl` | Transcripts, replies, tool names, timings, and brain used |
| `~/.local/state/auren/memory/` | What Auren remembers about you, as Markdown you can read and edit: `core.md`, `prefs.md`, `loops.md`, `people/`, `projects/`, `secrets.md` (mode 0600), and `index.sqlite`, a search index over those files and `history.jsonl` that can be deleted at any time and is rebuilt. Next to the folder: `memory.tombstones` (salted hashes of every secret value saved, 0600), `memory.lock` and `memory.gen` (a counter moved on when memory is turned on or off or wiped) |
| `~/.local/state/auren/daemon.log` | Activity, failures, questions, and diagnostic details |
| `~/.local/state/auren/jobs/` | Shell job output |
| `~/.local/state/auren/herdr-jobs.json` | Jobs Auren created in herdr |
| `~/.local/state/auren/update.log` | The most recent update's installation output |
| `~/.local/state/auren/phone/` | Paired phones (names, token hashes), the phone inbox, copies of files sent to the phone (newest 200), and the phone server's self-signed certificate and private key |
| `~/.cache/auren/profile-static.json` | Cached machine profile |
| `~/.cache/auren/source/` | The updater's source checkout |
| `$XDG_RUNTIME_DIR/auren/` | Current state, captions, confirmations in process memory, sockets, and brain working files |

### Memory

Memory is on by default on Linux and not available on macOS yet. Auren saves a fact when you ask it to
("remember that I use Zen for work") and looks things up when it needs them; it doesn't save anything
from a conversation on its own yet. `secrets.md` is never indexed, never searched and never put in the
prompt, and a secret is saved exactly as given (spaces, quotes and all). Past exchanges that mention
passwords, PINs, keys, codes or tokens are left out of the index. Nothing that holds a secret's value,
whatever its case, is indexed, searched, put in the prompt or said back when a fact is saved: not a past
exchange, not a fact (copied into `core.md`, say) and not a file's name (a project named after a
password). A secret saved now is found as it is anywhere, inside a longer word too, whatever its length
(`!@#`, `739` in `7390`); as words, runs of letters and digits with anything else a boundary, so
`entry=739`, `739/740` and `sticker=purple-otter-42` hold 739 and purple-otter-42; and in its file-name
form (`Café Door` is `caf-door`), cut to 60 characters as a long name's file is. That includes the values of secrets since forgotten or changed: each
value saved (one written into `secrets.md` by hand too, before any change to the files, a search or a
wipe) is kept as salted SHA-256 hashes, of its words and of the value as it is, in `memory.tombstones`,
next to the memory folder (mode 0600), so the conversation where you said an old password stays out of
search.

**Limitation:** a forgotten or changed secret is found again only as whole words or whole pieces (with up
to two characters more on either end, such as punctuation): inside a longer word, `xxxpurple-otter-42xxx`,
it isn't, since a hash can't be looked for inside a word. While the secret is saved, it is. The
arguments of memory tools, their errors and what `memory_secret` returns are not written to `daemon.log`,
`auren chat` doesn't show a secret's arguments, and `history.jsonl` records only the tools' names.

**Limitation:** a memory tool call is matched to its request by the conversation it comes from, not by
the request itself. A call the model sent before a wipe or a switch, delayed so long that it reaches Auren
only after the next request has begun, goes by that request's memory state: a fact it saves can come back
after the wipe. Auren's MCP server doesn't carry the generation its brain was started with yet.

**Limitation:** what you say and what Auren replies is written as it is, as before memory, to
`daemon.log` and `history.jsonl`. If you dictate a password ("remember my door code is 739"), it is in
those two files, even though memory keeps it out of search and the prompt.

- **Off:** say "turn off your memory" (or `auren memory off`, or `memory.enabled = false`). Nothing is read
  or written in the memory folder or next to it, and the prompt and tools are what they were without
  memory; with no memory saved yet (no fact, `memory.lock` alone doesn't count), turning it off writes `config.toml`
  alone. A `config.toml` that can't
  be read, isn't valid TOML, has a `memory` that isn't a table, or a `memory.enabled` that isn't `true` or
  `false` (`1` and `"true"` included) is memory off too, until it's fixed (logged once). `auren memory
  on|off` during an answer writes `config.toml` at once, as `auren config set` does, and the last write
  wins; Claude restarts after that answer. The files
  stay; "turn your memory back on" uses them again. Either way Claude restarts with a fresh conversation,
  after the answer in progress and before anything asked after it. The switch holds for every Auren
  process: an `auren chat` already open, or the daemon after `memory.enabled` was changed by hand, starts
  its Claude again before its next answer, and a memory tool call already on its way finds memory off and
  does nothing.
- **Wipe:** say "wipe your memory". Auren asks first, at every approval level, and only your "yes" as the
  next thing you say deletes the `~/.local/state/auren/memory/` folder (the index too); anything else
  cancels it. It keeps `memory.tombstones` (so old secrets stay out of search) and does not delete
  `history.jsonl`. A wipe you confirm while memory is off may write `memory.lock`, `memory.gen` and
  `memory.tombstones` (the hashes of secrets written into `secrets.md` by hand) next to the folder. The index is kept with SQLite's
  secure delete, so what is taken out of it (an exchange found to hold a secret later) is overwritten on
  disk, not only unlisted. You can also delete the folder yourself, or edit or delete any of its files; the index follows the files.

With memory on, Auren can also speak first (Linux only): a reminder you set, a finished agent job, a low
battery, an update, a short briefing, and, if you turn on `proactive.heartbeat`, a remark of its own now
and then (at most `proactive.daily_cap` a day). To do that it checks every 45 seconds whether the screen is
locked, whether notifications are muted, whether a window is fullscreen and whether another app is using
the microphone. Those checks stay on the PC. What it has already said is kept in `.proactive.json` in the
memory folder, with how many heartbeat remarks were heard today; job names in its keys are hashed, and a
job name that holds a saved secret's value isn't written there at all. A reminder, alert or briefing that
would say a saved secret's value is said plainly instead, and a heartbeat remark that would is dropped.
What Auren says first joins the conversation: it is kept in `history.jsonl`, and the brain is told it with
your next message, as it is told its own replies. Turn it off with `proactive.briefing = false` and
`proactive.interrupts = false` (the heartbeat is off unless you set `proactive.heartbeat = true`); with
memory off, none of it runs and nothing is sent.

History and daemon/job logs have **no automatic expiry or rotation**. The panel reads recent history
to show the last exchange and daily counts. `auren-ctl forget` resets model conversation and pending
confirmations; it does not delete history, logs, routines, settings, or text already typed into an app.

To remove Auren's retained conversation and machine data, stop Auren and its mascot first, then delete
`~/.local/state/auren/` and `~/.cache/auren/`. Removing `~/.config/auren/` also deletes your API key,
routines, and settings. Stop any active update before removing its cache or runtime files. Delete the
runtime folder only after Auren, its mascot, and any updater have stopped.

The phone app keeps the PC's addresses and certificate fingerprint, its token, the inbox it has synced and downloaded files in its own
private storage; uninstalling the app or `auren phone revoke` removes its access.

Claude requests use `--no-session-persistence`; Codex requests use `--ephemeral`. These flags do not
remove Auren's own history files or control provider-side retention. Browser history, downloads,
clipboard-manager history, herdr sessions, and logs kept by other software are outside these folders.
