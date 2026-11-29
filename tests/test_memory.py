"""Memory (decision 0004): the files, the index, the core, the tools, and the daemon's switch and wipe.
Everything here runs in a temporary folder (conftest's _own_memory); nothing waits on time or threads."""

import asyncio
import json
import os
import sqlite3
import stat

import pytest

from auren import daemon, live, memory, settings, tools
from auren.memory import cli as memory_cli
from auren.memory import core, index
from auren.memory.store import SECRETS, Store, parse_line
from auren.tools import Runtime

SESSION = daemon.SESSION


DAY = "2026-11-29"


@pytest.fixture(autouse=True)
def _one_day(monkeypatch):
    """The date facts are saved and used on doesn't change in the middle of a test (at midnight)."""
    from auren.memory import store
    monkeypatch.setattr(store, "today", lambda: DAY)


def today():
    return DAY


def mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.fixture
def st():
    return memory.open_store()


def call(tool, **args):
    return Runtime(memory.ROOT.parent / "tools.sock").call("daemon", tool, args)[0]


# --- the files ----------------------------------------------------------------------------------------

def test_a_fact_is_a_list_item_with_its_fields_in_a_comment(st):
    f = st.save("Uses Zen for work", "prefs")
    assert (memory.ROOT / "prefs.md").read_text() == (
        f"# Preferences\n\n- Uses Zen for work <!-- id={f.id} saved={today()} -->\n")
    assert len(f.id) == 6 and int(f.id, 16) >= 0
    again = parse_line(f.line(), "prefs.md")
    assert (again.text, again.id, again.fields) == (f.text, f.id, f.fields)


def test_saves_go_to_their_files_and_come_back(st):
    st.save("Name is Sam", "core", pinned=True)
    st.save("Mira is the sister", "people", "Mira")
    st.save("Moves billing to Postgres 17", "projects", "Billing migration")
    st.save("Call the landlord", "loops")
    st.save("hunter22", "secrets", "router")
    assert st.files() == ["core.md", "loops.md", "people/mira.md", "projects/billing-migration.md"]
    assert [f.text for f in st.facts()] == ["Name is Sam", "Call the landlord", "Mira is the sister",
                                            "Moves billing to Postgres 17"]
    assert st.facts(["core.md"])[0].pinned
    assert (memory.ROOT / "people/mira.md").read_text().startswith("# Mira\n")
    assert st.secret("router").text == "router: hunter22" and st.secret_names() == ["router"]
    assert st.count() == 5


def test_the_same_fact_twice_is_kept_once(st):
    a = st.save("Likes tea", "prefs")
    b = st.save("  likes   TEA ", "prefs")
    assert a.id == b.id and len(st.facts()) == 1


def test_text_is_one_line_and_cant_hide_its_id(st):
    f = st.save("Likes\ntea <!-- id=000000 pinned --> a lot", "prefs")
    back = st.facts(["prefs.md"])[0]
    assert back.id == f.id and not back.pinned and "\n" not in back.text and "<!--" not in back.text
    s = st.save("x", "secrets", "router: admin")
    assert s.name == "router admin" and st.secret("router admin").text.endswith(": x")


def test_bad_places_and_empty_text_are_refused(st):
    for args in (("x", "diary"), ("", "core"), ("x", "people"), ("x", "secrets")):
        with pytest.raises(ValueError):
            st.save(*args)
    assert not memory.ROOT.exists()


def test_hand_written_lines_are_kept_and_hand_written_items_are_facts(st):
    memory.ROOT.mkdir(mode=0o700)
    (memory.ROOT / "prefs.md").write_text("# Prefs\n\nSome prose I wrote.\n\n- Runs on Saturdays\n")
    hand = st.facts()[0]
    assert hand.text == "Runs on Saturdays" and hand.id == st.facts()[0].id      # its id comes from its text
    st.save("Likes tea", "prefs")
    text = (memory.ROOT / "prefs.md").read_text()
    assert text.startswith("# Prefs\n\nSome prose I wrote.\n\n- Runs on Saturdays <!-- id=" + hand.id)
    assert st.find(hand.id)[0].text == "Runs on Saturdays"


def test_files_are_private_and_secrets_md_is_0600(st):
    st.save("Name is Sam")
    st.save("hunter22", "secrets", "router")
    st.save("Mira is the sister", "people", "Mira")
    assert mode(memory.ROOT) == 0o700 and mode(memory.ROOT / "people") == 0o700
    assert mode(memory.ROOT / SECRETS) == 0o600
    assert mode(memory.ROOT / "core.md") == 0o600 and mode(memory.ROOT / "people/mira.md") == 0o600


def test_a_write_that_fails_leaves_the_old_file_and_no_temporary_one(st, monkeypatch):
    st.save("Name is Sam")
    before = (memory.ROOT / "core.md").read_text()

    def broken(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        st.save("Likes tea")
    assert (memory.ROOT / "core.md").read_text() == before
    assert sorted(p.name for p in memory.ROOT.iterdir()) == ["core.md"]


def test_forget_pin_touch_close_and_replace(st):
    tea = st.save("Likes tea", "prefs")
    mira = st.save("Mira is the sister", "people", "Mira")
    pinned = st.pin(tea)
    assert pinned.file == "core.md" and pinned.id == tea.id and pinned.pinned
    assert [f.id for f in st.facts(["prefs.md"])] == []
    assert not st.pin(pinned, False).pinned and st.facts(["core.md"])[0].file == "core.md"
    st.touch(st.facts(["core.md"]))
    assert st.facts(["core.md"])[0].fields["used"] == today()
    loop = st.save("Call the landlord", "loops")
    st.close(loop)
    assert st.facts(["loops.md"]) == [] and st.facts(["loops.md"], inactive=True)[0].fields["closed"] == today()
    new = st.replace(st.save("Edits in VS Code", "prefs"), "Edits in Neovim")
    assert [f.text for f in st.facts(["prefs.md"])] == ["Edits in Neovim"]
    assert st.facts(["prefs.md"], inactive=True)[0].fields["replaced"] == new.id
    st.remove(mira)
    assert not (memory.ROOT / "people/mira.md").exists()       # nothing left about her: the file goes
    with pytest.raises(ValueError):
        st.remove(mira)
    with pytest.raises(ValueError):
        st.pin(st.save("x", "secrets", "router"))


def test_find_by_id_or_by_all_the_words(st):
    a = st.save("Uses Zen for work", "prefs")
    st.save("Uses Chrome for banking", "prefs")
    st.save("x", "secrets", "router")
    assert st.find(a.id) == [a] and len(st.find("uses")) == 2 and st.find("zen work")[0].id == a.id
    assert st.find("router") == [] and st.find("router", secrets=True)[0].secret


def test_wipe_deletes_the_folder(st):
    st.save("Name is Sam")
    memory.open_index().search("Sam")
    assert st.wipe() and not memory.ROOT.exists() and not st.wipe()


# --- the index ----------------------------------------------------------------------------------------

def history(*records):
    with memory.HISTORY_FILE.open("a") as f:
        for at, said, reply, used in records:
            f.write(json.dumps({"at": at, "source": "voice", "transcript": said, "reply": reply, "tools": used}) + "\n")


def test_search_finds_facts_and_past_exchanges(st):
    st.save("Mira is the sister", "people", "Mira")
    history((1764000000.5, "which pizza place was it", "Forno Rosso.", []))
    hits = memory.open_index().search("pizza sister")
    assert [(h.kind, h.text) for h in hits] == [("fact", "Mira is the sister"),
                                                ("exchange", "You said: which pizza place was it\nAuren: Forno Rosso.")]
    assert hits[1].at == index.day(1764000000.5) and hits[0].file == "people/mira.md"
    assert mode(memory.ROOT / index.NAME) == 0o600


def test_secrets_are_never_indexed_or_returned(st):
    st.save("purple-otter-42", "secrets", "wifi")
    history((1.0, "what's the wifi password", "Here.", []),
            (2.0, "fill in the wifi page", "Done.", ["memory_secret"]),
            (3.0, "connect me", "The key is purple-otter-42.", []),
            (4.0, "my access key is xyz", "Got it.", ["memory_save"]))
    ix = memory.open_index()
    assert ix.search("wifi password purple otter key connect access", facts=50, exchanges=50) == []
    with sqlite3.connect(memory.ROOT / index.NAME) as db:
        bodies = " ".join(r[0] for r in db.execute("SELECT body FROM docs"))
    assert "purple" not in bodies and "wifi" not in bodies


def test_the_index_follows_the_files_and_the_history(st):
    ix = memory.open_index()
    assert ix.search("tea") == []
    st.save("Likes tea", "prefs")
    assert [h.text for h in ix.search("tea")] == ["Likes tea"]
    (memory.ROOT / "prefs.md").write_text("# Prefs\n\n- Likes green tea a lot\n")   # an edit by hand
    assert [h.text for h in ix.search("tea")] == ["Likes green tea a lot"]
    history((1.0, "what about the gym", "Mondays.", []))
    with memory.HISTORY_FILE.open("a") as f:
        f.write('{"at": 2.0, "transcript": "gym again')              # still being written: not read yet
    assert len(ix.search("gym")) == 1
    with memory.HISTORY_FILE.open("a") as f:
        f.write('", "reply": "Fridays."}\n')
    assert len(ix.search("gym")) == 2
    memory.HISTORY_FILE.write_text("")                              # replaced by a shorter one
    assert ix.search("gym") == []


def test_the_history_offset_is_read_under_the_write_lock(st, monkeypatch):
    """Two searches at once (tools run in threads; `auren memory` is another process) mustn't both read the
    same offset and add the same lines twice: when it is read, nobody else can write. Checked directly,
    not by racing threads."""
    st.save("Likes tea")
    memory.open_index().search("tea")
    history((1.0, "gym question", "Mondays.", []))
    seen = []
    real = index.Index._meta

    def meta(db, key):
        if key == "history":
            other = sqlite3.connect(memory.ROOT / index.NAME, timeout=0)
            try:
                other.execute("BEGIN IMMEDIATE")
                seen.append("free")
            except sqlite3.OperationalError:
                seen.append("locked")
            finally:
                other.close()
        return real(db, key)
    monkeypatch.setattr(index.Index, "_meta", staticmethod(meta))
    assert len(memory.open_index().search("gym")) == 1
    assert seen == ["locked"]


def test_a_corrupt_index_is_built_again(st, caplog):
    st.save("Likes tea", "prefs")
    memory.open_index().search("tea")
    (memory.ROOT / index.NAME).write_bytes(b"this is not a database" * 100)
    assert [h.text for h in memory.open_index().search("tea")] == ["Likes tea"]
    assert "building it again" in caplog.text


def test_an_index_from_another_version_is_built_again(st, monkeypatch):
    st.save("Likes tea", "prefs")
    memory.open_index().search("tea")
    monkeypatch.setattr(index, "VERSION", "2")
    assert [h.text for h in memory.open_index().search("tea")] == ["Likes tea"]


def test_queries_drop_stop_words_and_quote_the_rest():
    assert index.query("what's my sister's name?") == '"sister" OR "name"'
    assert index.query('the "AND" OR NOT') == '"not"'
    assert index.query("the") == '"the"' and index.query("!!") == ""


# --- the core -----------------------------------------------------------------------------------------

def test_the_core_has_pinned_facts_first_then_the_latest(st):
    st.save("Old fact", "core")
    st.save("Name is Sam", "core", pinned=True)
    page = st.read("core.md")
    page.facts[0].fields["saved"] = "2020-01-01"
    st.write(page)
    st.save("New fact", "core")
    assert core.render(st) == "- Name is Sam\n- New fact\n- Old fact"


def test_the_core_stays_within_its_budget(st):
    st.save("Pinned and short", "core", pinned=True)
    st.save("A pinned fact far too long to fit " + "x" * 400, "core", pinned=True)
    for i in range(50):
        st.save(f"Fact number {i} with a few words", "core")
    picked = core.picked(st, budget=60)
    assert picked[0].text == "Pinned and short" and all("far too long" not in f.text for f in picked)
    assert core.tokens("".join(f"- {f.text}\n" for f in picked)) <= 60
    assert len(picked) > 3
    assert core.tokens(core.render(st)) <= core.BUDGET


# --- what is said ---------------------------------------------------------------------------------------

TOGGLE_ON = ["turn on your memory", "Turn your memory back on.", "switch the memory on", "memory on",
             "okay auren, turn your memory on please", "turn back on your memory"]
TOGGLE_OFF = ["turn off your memory", "Turn your memory off!", "switch off the memory", "Memory off.",
              "hey auren please turn off your memory"]
WIPE_SAID = ["wipe your memory", "Erase all of your memory.", "delete your memory about me", "please wipe the memory",
             "auren, erase your memory of me"]
FRESH = ["start fresh", "new conversation", "forget everything", "reset the conversation"]
NONE_OF_THEM = ["clear your memory", "what's in your memory", "turn off the lights", "the memory of the trip",
                "remember to turn off your memory tomorrow", "wipe the table", "memory leak on the server"]


def test_the_switch_phrases(monkeypatch):
    for s in TOGGLE_ON + TOGGLE_OFF:
        m = daemon.MEMORY_TOGGLE.match(s)
        assert m, s
        assert ((m["a"] or m["b"] or m["c"]).lower() == "on") == (s in TOGGLE_ON), s
    for s in WIPE_SAID:
        assert daemon.MEMORY_WIPE.match(s), s


def test_no_phrase_is_taken_by_two_patterns_and_clear_your_memory_is_none():
    patterns = {"fresh": daemon.FORGET, "toggle": daemon.MEMORY_TOGGLE, "wipe": daemon.MEMORY_WIPE}
    for s in TOGGLE_ON + TOGGLE_OFF + WIPE_SAID + FRESH + NONE_OF_THEM:
        assert sum(bool(p.match(s)) for p in patterns.values()) <= 1, s
    for s in FRESH:
        assert daemon.FORGET.match(s), s
    for s in NONE_OF_THEM:
        assert not any(p.match(s) for p in patterns.values()), s


# --- the tools, with memory on --------------------------------------------------------------------------

def test_save_search_secret_forget_and_pin():
    assert call("memory_save", text="Uses Zen for work", where="prefs").startswith("saved [")
    assert call("memory_save", text="hunter22", where="secrets", name="router") == "saved a secret called 'router'"
    found = call("memory_search", words="zen browser")
    assert found.startswith("[") and "(prefs) Uses Zen for work" in found
    assert "hunter22" not in call("memory_search", words="router hunter22")
    assert call("memory_secret", name="router") == "hunter22"
    assert call("memory_secret", name="bank") == "no secret called 'bank'; saved ones: router"
    fid = found[1:7]
    assert call("memory_pin", what=fid) == f"pinned [{fid}]"
    assert call("memory_pin", what="Likes short replies").startswith("saved and pinned [")
    assert call("memory_forget", what="router") == "forgot the secret 'router'"
    call("memory_save", text="Uses Chrome for banking", where="prefs")
    assert call("memory_forget", what="uses").startswith("several match")
    assert call("memory_forget", what=fid) == "forgot: Uses Zen for work"
    assert call("memory_forget", what="nothing like this") == "nothing saved matches that"
    assert call("memory_save", text="x", where="diary").startswith("error: where must be one of")


def test_search_marks_what_it_found_as_used(st):
    f = st.save("Uses Zen for work", "prefs")
    assert "used" not in st.facts()[0].fields
    call("memory_search", words="zen")
    assert st.find(f.id)[0].fields["used"] == today()


def test_what_was_asked_to_be_kept_stays_out_of_logs_and_live_text():
    logged = tools._loggable({"text": "hunter22", "where": "secrets", "name": "router"}, "memory_save")
    assert "hunter22" not in logged and "router" not in logged and "secrets" not in logged
    for name in memory.TOOLS:
        phrase, _ = live.describe(name, {"text": "hunter22", "name": "router", "words": "router", "what": "router"})
        assert "hunter22" not in phrase and "router" not in phrase, name
        assert live.notice_kind(name) is None
    for name in memory.TOOLS:
        t = tools.TOOLS[name]
        assert t.repeatable == (name in {"memory_search", "memory_secret"})


# --- the daemon: the switch and the wipe ----------------------------------------------------------------

class _Brain:
    mode, using_backup = "auto", False

    def __init__(self):
        self.asked, self.forgot = [], 0

    def forget(self):
        self.forgot += 1

    def set_codex(self, model, effort):
        pass

    def ask(self, text):
        self.asked.append(text)
        yield ("say", "ok")


class _Harness(daemon.Daemon):
    def __init__(self, tmp_path):
        self.settings = settings.load()             # config.toml as it is (conftest's temporary one)
        self.tools = Runtime(tmp_path / "tools.sock")
        self.brain = _Brain()
        self.voice = self.profile = self.listening = None
        self.vocab = []
        self.said, self.history, self.shown = [], [], []
        self._request = ""

    async def say(self, text):
        self.said.append(text)

    def set_state(self, state, detail="", **extra):
        self.shown.append((state, detail))

    def _history(self, record):
        self.history.append(record)

    def _refresh_state(self):
        pass


async def settle():
    """Let what the daemon started in the background (Claude starting again) finish: callbacks it
    scheduled run first (sleep(0)), then every task they made is waited for. No timing involved."""
    while True:
        await asyncio.sleep(0)
        rest = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        if not rest:
            return
        await asyncio.gather(*rest)


def run(tmp_path, *said, level="ask"):
    async def go():
        d = _Harness(tmp_path)
        d.busy = asyncio.Lock()
        d.loop = asyncio.get_running_loop()
        d.tools.set_level(level)
        for s in said:
            await d.respond(s, source="voice")
            await settle()
        return d
    return asyncio.run(go())


def test_turning_memory_off_and_on_by_voice(tmp_path):
    d = run(tmp_path, "turn off your memory")
    assert settings.current()["memory.enabled"] is False and not memory.enabled()
    assert d.brain.forgot == 1 and d.brain.asked == []
    assert d.said == ["Okay, memory's off. I won't remember or look up anything until you turn it back on."]
    assert d.history[-1]["source"] == "forget"
    d = run(tmp_path, "memory off", "turn your memory back on")
    assert d.said == ["My memory is already off.", "Okay, memory's on."] and d.brain.forgot == 1
    assert memory.enabled()


def test_the_switch_on_macos_says_it_isnt_there(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "MAC", True)
    d = run(tmp_path, "turn off your memory")
    assert d.said == ["Memory only works on Linux for now."] and d.brain.forgot == 0


@pytest.mark.parametrize("level", ["ask", "never"])
def test_a_wipe_is_asked_first_at_every_level(tmp_path, st, level):
    st.save("Name is Sam")
    d = run(tmp_path, "wipe your memory", "yes", level=level)
    assert d.said == ["Wipe everything I remember about you? This can't be undone.", "Done. My memory of you is wiped."]
    assert not memory.ROOT.exists() and d.brain.forgot == 1 and d.brain.asked == []


def test_a_no_keeps_the_memory(tmp_path, st):
    st.save("Name is Sam")
    d = run(tmp_path, "wipe your memory", "no")
    assert memory.ROOT.exists() and st.facts()[0].text == "Name is Sam" and d.brain.forgot == 0


def test_nothing_to_wipe(tmp_path):
    d = run(tmp_path, "erase your memory")
    assert d.said == ["There's nothing in my memory to wipe."]


def test_clear_your_memory_goes_to_the_brain(tmp_path):
    d = run(tmp_path, "clear your memory")
    assert d.brain.asked and d.brain.forgot == 0


def test_reload_starts_claude_again_when_the_switch_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "vocabulary", lambda profile: [])

    async def go():
        d = _Harness(tmp_path)
        d.busy, d.loop = asyncio.Lock(), asyncio.get_running_loop()
        settings.set_value("memory.enabled", "false")
        await d.command("reload")
        await settle()
        return d
    d = asyncio.run(go())
    assert d.brain.forgot == 1 and d.settings["memory.enabled"] is False


# --- the command line and the settings ------------------------------------------------------------------

def test_auren_memory(capsys, monkeypatch, st):
    told = []
    monkeypatch.setattr(settings, "_tell_daemon", lambda: told.append(1) or "")
    assert memory_cli.main(["off"]) == 0 and not memory.enabled() and told == [1]
    assert "memory off" in capsys.readouterr().out
    assert memory_cli.main(["on"]) == 0 and memory.enabled()
    capsys.readouterr()
    assert memory_cli.main(["show"]) == 0 and "nothing saved yet" in capsys.readouterr().out
    st.save("Name is Sam")
    assert memory_cli.main([]) == 0
    out = capsys.readouterr().out
    assert "memory: on" in out and "files: 1" in out and f"of {core.BUDGET} tokens" in out
    assert memory_cli.main(["show"]) == 0 and "- Name is Sam <!--" in capsys.readouterr().out
    assert memory_cli.main(["path"]) == 0 and capsys.readouterr().out.strip() == str(memory.ROOT)
    assert memory_cli.main(["wipe"]) == 2 and memory_cli.main(["on", "now"]) == 2
    assert memory.ROOT.exists()


def test_the_new_settings():
    d = settings.defaults()
    assert (d["memory.enabled"], d["memory.extract"]) == (True, True)
    assert (d["proactive.briefing"], d["proactive.interrupts"], d["proactive.heartbeat"]) == (True, True, False)
    assert (d["proactive.heartbeat_minutes"], d["proactive.daily_cap"]) == (30, 3)
    with pytest.raises(ValueError):
        settings.set_value("proactive.heartbeat_minutes", "1")
    with pytest.raises(ValueError):
        settings.set_value("memory.enabled", "maybe")
    assert settings.set_value("proactive.daily_cap", "0") == 0


def test_a_store_on_its_own_folder(tmp_path):
    s = Store(tmp_path / "elsewhere")
    s.save("Likes tea")
    assert (tmp_path / "elsewhere/core.md").exists() and not memory.ROOT.exists()
