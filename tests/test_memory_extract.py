"""Extraction, ageing and the Memory page (decision 0004, PR 2). Everything lives in conftest's temporary
memory folder; the model is a fake `ask`."""

import asyncio
import datetime
import json
import types

import pytest

from auren import daemon, memory, settings
from auren.brain import BrainError, UsageLimit
from auren.memory import age, core, extract, page
from auren.memory.extract import Exchange, Op

DAY = datetime.date.today().isoformat()


def ago(days: int) -> str:
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


@pytest.fixture
def st():
    return memory.open_store()


def answering(*ops, calls=None):
    """A fake model that answers these ops (and records what it was sent)."""
    def ask(system, message):
        if calls is not None:
            calls.append(json.loads(message))
        return json.dumps({"ops": list(ops)})
    return ask


def ex(said, reply="Okay."):
    return Exchange(said, reply)


def all_facts(st):
    return st.facts(inactive=True)


def age_fact(st, file, text, saved=None, used=None):
    pg = st.read(file)
    for f in pg.facts:
        if f.text == text:
            if saved:
                f.fields["saved"] = saved
            if used:
                f.fields["used"] = used
            elif "used" in f.fields:
                del f.fields["used"]
    st.write(pg)


# --- check: what the model's operations may do --------------------------------------------------------

def test_an_add_is_checked_and_doubles_in_one_answer_are_dropped(st):
    ops = extract.facts([ex("I work at Acme as a designer")], store=st, ask=answering(
        {"op": "add", "where": "core", "text": "Works at Acme as a designer", "from": [1]},
        {"op": "add", "where": "core", "text": "works at acme as a designer.", "from": [1]},
        {"op": "add", "where": "nowhere", "text": "Somewhere else"},
        {"op": "add", "where": "people", "text": "Has no name"},
        {"op": "add", "where": "people", "name": "Sam", "text": "Sam is the user's brother", "from": [1]},
        {"op": "fly", "text": "Not an op"},
        {"op": "add", "where": "core", "text": "   "}))
    assert [(o.op, o.where, o.name, o.text, o.sources) for o in ops] == [
        ("add", "core", "", "Works at Acme as a designer", (0,)),
        ("add", "people", "Sam", "Sam is the user's brother", (0,))]
    assert not memory.ROOT.exists()              # facts() writes nothing


def test_an_id_must_be_one_it_was_shown_and_a_pinned_fact_is_only_mentioned(st):
    tea = st.save("Likes tea", "prefs")
    name = st.save("Name is Sam", "core", pinned=True)
    ops = extract.facts([ex("I still like tea, and call me Sam")], store=st, ask=answering(
        {"op": "update", "id": "ffffff", "text": "Unknown"},
        {"op": "replace", "id": name.id, "text": "Name is Bob"},
        {"op": "close", "id": name.id},
        {"op": "mentioned", "id": name.id},
        {"op": "update", "id": tea.id, "text": "likes tea"},
        {"op": "update", "id": tea.id.upper(), "text": "Likes green tea"}))
    assert [(o.op, o.id, o.text) for o in ops] == [
        ("mentioned", name.id, ""), ("mentioned", tea.id, ""), ("update", tea.id, "Likes green tea")]


def test_the_model_is_shown_saved_facts_but_never_secrets(st):
    st.save("Likes tea", "prefs")
    st.save("hunter2", "secrets", "wifi")
    calls = []
    extract.facts([ex("hello")], store=st, ask=answering(calls=calls))
    sent = json.dumps(calls)
    assert "Likes tea" in sent and "hunter2" not in sent and "wifi" not in sent


def test_an_exchange_holding_a_secret_is_not_sent(st):
    st.save("hunter2", "secrets", "wifi")
    calls = []
    extract.facts([ex("the wifi is hunter2"), ex("I like tea")], store=st, ask=answering(calls=calls))
    sent = json.dumps(calls)
    assert "hunter2" not in sent and "I like tea" in sent
    calls.clear()
    assert extract.facts([ex("the wifi is hunter2")], store=st, ask=answering(calls=calls)) == []
    assert calls == []                           # nothing left to send: no call


def test_an_op_holding_or_looking_like_a_secret_is_dropped(st):
    st.save("hunter2", "secrets", "wifi")
    ops = extract.facts([ex("hi")], store=st, ask=answering(
        {"op": "add", "where": "core", "text": "Wifi password is hunter2"},
        {"op": "add", "where": "core", "text": "Their password is swordfish"},
        {"op": "add", "where": "core", "text": "Likes tea"}))
    assert [o.text for o in ops] == ["Likes tea"]


@pytest.mark.parametrize("text", ["Takes medication for asthma", "Was diagnosed with diabetes",
                                  "Earns a salary of 90k", "Has debts on two credit cards", "Owes Sam $200"])
def test_health_and_money_are_dropped_unless_the_user_said_remember(st, text):
    op = {"op": "add", "where": "core", "text": text, "from": [1]}
    assert extract.facts([ex("so anyway")], store=st, ask=answering(op)) == []
    kept = extract.facts([ex("please remember this")], store=st, ask=answering(op))
    assert [o.text for o in kept] == [text]
    # "remember" said in another exchange than the one it came from doesn't count
    other = {**op, "from": [2]}
    assert extract.facts([ex("remember to call"), ex("so anyway")], store=st, ask=answering(other)) == []


def test_ordinary_facts_are_not_taken_for_health_or_money():
    for text in ("Works at Acme as a designer", "Prefers short answers", "Is learning Rust"):
        assert not extract.sensitive(text)


def test_an_unreadable_answer_is_no_ops(st):
    for answer in ("", "sure!", '{"ops": "none"}', "[1, 2]", '{"ops": [1, "x"]}'):
        assert extract.facts([ex("hi")], store=st, ask=lambda s, m, a=answer: a) == []


# --- apply: code makes the changes ---------------------------------------------------------------------

def test_an_add_is_saved_marked_auto(st):
    done = extract.apply([Op("add", "Likes tea", "prefs")], store=st)
    (op, f), = done
    assert f.file == "prefs.md" and f.fields["auto"] == DAY
    assert [x.text for x in st.facts(["prefs.md"])] == ["Likes tea"]


def test_an_add_already_saved_anywhere_or_nearly_in_its_file_is_only_marked_used(st):
    tea = st.save("Likes tea", "core")
    age_fact(st, "core.md", "Likes tea", saved=ago(200))
    coffee = st.save("Drinks black coffee every morning before work", "prefs")
    age_fact(st, "prefs.md", coffee.text, saved=ago(200))
    done = extract.apply([Op("add", "likes tea.", "prefs"),
                          Op("add", "Drinks black coffee every single morning before work", "prefs")], store=st)
    assert done == []
    assert len(st.facts()) == 2
    assert {f.id: f.fields.get("used") for f in st.facts()} == {tea.id: DAY, coffee.id: DAY}


def test_a_similar_fact_in_another_file_is_still_added(st):
    st.save("Drinks black coffee every morning before work", "prefs")
    done = extract.apply([Op("add", "Drinks black coffee every single morning before work", "core")], store=st)
    assert len(done) == 1 and done[0][1].file == "core.md"


def test_update_replace_and_close(st):
    tea = st.save("Likes tea", "prefs")
    city = st.save("Lives in Lisbon", "core")
    job = st.save("Waiting on the passport renewal", "loops")
    known = {f.id: f for f in st.facts()}
    done = extract.apply([Op("update", "Likes green tea", id=tea.id, fact=known[tea.id]),
                          Op("replace", "Lives in Porto", id=city.id, fact=known[city.id]),
                          Op("close", id=job.id, fact=known[job.id])], store=st)
    assert [op.op for op, _ in done] == ["update", "replace", "close"]
    by_text = {f.text: f for f in all_facts(st)}
    assert by_text["Likes green tea"].fields["auto"] == DAY and by_text["Likes green tea"].id == tea.id
    porto = by_text["Lives in Porto"]
    assert porto.fields["auto"] == DAY and porto.id != city.id
    assert by_text["Lives in Lisbon"].fields.get("replaced") == porto.id
    assert by_text["Waiting on the passport renewal"].fields.get("closed") == DAY
    assert {f.text for f in st.facts()} == {"Likes green tea", "Lives in Porto"}     # the old ones aren't active


def test_a_fact_pinned_or_forgotten_since_is_left_alone(st):
    tea = st.save("Likes tea", "prefs")
    gone = st.save("Lives in Lisbon", "core")
    known = {f.id: f for f in st.facts()}
    st.pin(known[tea.id])
    st.remove(known[gone.id])
    done = extract.apply([Op("update", "Likes green tea", id=tea.id, fact=known[tea.id]),
                          Op("close", id=gone.id, fact=known[gone.id])], store=st)
    assert done == []
    assert [f.text for f in st.facts()] == ["Likes tea"]


def test_apply_does_nothing_once_memory_was_switched(st):
    gen = memory.state()[1]
    memory.switch(False)
    memory.switch(True)
    assert extract.apply([Op("add", "Likes tea", "prefs")], store=st, gen=gen, checkpoint=10) is None
    assert st.facts() == [] and extract.load_checkpoint(st) == 0


def test_apply_drops_a_secret_saved_meanwhile(st):
    op = Op("add", "Router code is 4417", "core")
    st.save("4417", "secrets", "router")
    assert extract.apply([op], store=st) == []
    assert st.facts() == []


def test_extraction_can_never_save_a_secret(st):
    with pytest.raises(ValueError):
        st.save("hunter2", "secrets", "wifi", auto=True)


# --- the checkpoint and history.jsonl -------------------------------------------------------------------

def record(said, reply="Okay.", gen=None, **extra):
    rec = {"at": 1.0, "source": "voice", "transcript": said, "reply": reply, **extra}
    if gen is not None:
        rec["memory"] = gen
    return json.dumps(rec) + "\n"


def write_history(*lines, append=False):
    with memory.HISTORY_FILE.open("a" if append else "w") as f:
        f.write("".join(lines))


def test_run_reads_new_exchanges_once_and_the_checkpoint_moves_on(st):
    gen = memory.state()[1]
    write_history(record("I like tea", gen=gen))
    calls = []
    add = {"op": "add", "where": "prefs", "text": "Likes tea", "from": [1]}
    assert extract.run(ask=answering(add, calls=calls)) == 1
    assert extract.load_checkpoint(st) == memory.HISTORY_FILE.stat().st_size
    assert extract.run(ask=answering(add, calls=calls)) == 0
    assert len(calls) == 1                      # nothing new: no call
    write_history(record("I work at Acme", gen=gen), append=True)
    assert extract.run(ask=answering({"op": "add", "where": "core", "text": "Works at Acme"}, calls=calls)) == 1
    (only,) = calls[1]["exchanges"]
    assert "I work at Acme" in only["text"] and "I like tea" not in only["text"]
    assert {f.text for f in st.facts()} == {"Likes tea", "Works at Acme"}


def test_a_failed_call_leaves_the_checkpoint(st):
    gen = memory.state()[1]
    write_history(record("I like tea", gen=gen))

    def limited(system, message):
        raise UsageLimit("both brains are limited")
    assert extract.run(ask=limited) == 0
    assert extract.load_checkpoint(st) == 0

    def broken(system, message):
        raise BrainError("not installed")
    assert extract.run(ask=broken) == 0
    assert extract.run(ask=answering({"op": "add", "where": "prefs", "text": "Likes tea"})) == 1


def test_only_exchanges_had_with_memory_on_in_this_generation_are_read(st):
    gen = memory.state()[1]
    write_history(record("said while off"), record("said before a wipe", gen=gen - 1 if gen else 99),
                  record("", gen=gen), record("cancelled", "(cancelled)", gen=gen),
                  record("my wifi password", gen=gen, tools=["memory_secret"]),
                  record("", gen=gen, source="forget"), record("I like tea", gen=gen),
                  record("true is not a generation", gen=True))
    calls = []
    extract.run(ask=answering(calls=calls))
    assert len(calls) == 1
    sent = [e["text"] for e in calls[0]["exchanges"]]
    assert len(sent) == 1 and "I like tea" in sent[0]


def test_a_line_being_written_waits_and_a_new_history_is_read_from_the_start(st):
    gen = memory.state()[1]
    write_history(record("I like tea", gen=gen), '{"transcript": "half')
    got, end = extract.pending(memory.HISTORY_FILE, 0, gen)
    assert [e.said for e in got] == ["I like tea"] and end == len(record("I like tea", gen=gen))
    write_history(record("new file", gen=gen))
    got, _ = extract.pending(memory.HISTORY_FILE, 10_000, gen)
    assert [e.said for e in got] == ["new file"]


def test_a_batch_is_at_most_batch_long_and_run_goes_on(st, monkeypatch):
    gen = memory.state()[1]
    monkeypatch.setattr(extract, "BATCH", 2)
    write_history(*(record(f"thing {i}", gen=gen) for i in range(5)))
    calls = []
    extract.run(ask=answering(calls=calls))
    assert [len(c["exchanges"]) for c in calls] == [2, 2, 1]
    assert extract.load_checkpoint(st) == 0      # nothing saved: no memory folder made for the checkpoint
    assert not memory.ROOT.exists()


def test_a_bad_checkpoint_reads_from_the_start(st):
    st.save("Likes tea", "prefs")
    for text in ("", "nope", '{"offset": -1}', '{"offset": true}', "[3]"):
        extract.checkpoint_file(st).write_text(text)
        assert extract.load_checkpoint(st) == 0


def test_extract_false_or_memory_off_runs_nothing(st):
    gen = memory.state()[1]
    write_history(record("I like tea", gen=gen))
    calls = []
    settings.save({"memory.extract": False})
    assert not extract.wanted()
    assert extract.run(ask=answering({"op": "add", "where": "prefs", "text": "Likes tea"}, calls=calls)) == 0
    settings.save({"memory.extract": True})
    assert extract.wanted()
    memory.switch(False)
    assert extract.run(ask=answering({"op": "add", "where": "prefs", "text": "Likes tea"}, calls=calls)) == 0
    assert extract.facts([ex("I like tea")], ask=answering(calls=calls)) == []
    assert calls == []
    assert not memory.ROOT.exists()


# --- ageing ---------------------------------------------------------------------------------------------

def test_a_fact_unused_for_90_days_leaves_the_core_and_search_brings_it_back(st):
    st.save("Old fact", "core")
    st.save("Old but pinned", "core", pinned=True)
    st.save("Used lately", "core")
    age_fact(st, "core.md", "Old fact", saved=ago(200))
    age_fact(st, "core.md", "Old but pinned", saved=ago(200))
    age_fact(st, "core.md", "Used lately", saved=ago(200), used=ago(10))
    assert core.render(st) == "- Old but pinned\n- Used lately"
    old = [f for f in st.facts() if f.text == "Old fact"]
    assert age.stale(old[0]) and old[0] in st.facts()        # still saved, still searchable
    st.touch(old)                                # search returned it
    assert "- Old fact" in core.render(st)


def test_the_age_is_the_later_of_saved_and_used():
    from auren.memory.store import Fact
    today = datetime.date(2026, 11, 29)
    assert age.stale(Fact("x", "core.md", {"saved": "2026-08-31"}), today)          # 90 days
    assert not age.stale(Fact("x", "core.md", {"saved": "2026-09-01"}), today)      # 89
    assert not age.stale(Fact("x", "core.md", {"saved": "2020-01-01", "used": "2026-11-01"}), today)
    assert not age.stale(Fact("x", "core.md", {}), today)                           # no date: kept
    assert not age.stale(Fact("x", "core.md", {"saved": "2020-01-01", "pinned": "1"}), today)


# --- the Memory page ------------------------------------------------------------------------------------

def test_status_with_memory_off_reads_and_makes_nothing():
    memory.switch(False)
    got = page.status(settings.load())
    assert got["enabled"] is False and "facts" not in got
    assert set(got["toggles"]) == set(page.TOGGLES)
    for how in (page.recent, page.core_facts, lambda: page.pin("abcdef"), lambda: page.delete("abcdef")):
        with pytest.raises(page.Refused, match="memory is off"):
            how()
    assert not memory.ROOT.exists()


def test_status_counts(st):
    st.save("Likes tea", "prefs")
    extract.apply([Op("add", "Works at Acme", "core")], store=st)
    st.save("hunter2", "secrets", "wifi")
    got = page.status(settings.load())
    assert (got["enabled"], got["facts"], got["secrets"], got["auto"]) == (True, 2, 1, 1)


def test_recent_lists_automatic_saves_newest_first_and_delete_forgets_one(st):
    st.save("Saved by hand", "prefs")
    extract.apply([Op("add", "Works at Acme", "core")], store=st)
    extract.apply([Op("add", "Likes tea", "prefs")], store=st)
    pg = st.read("core.md")
    pg.facts[0].fields["auto"] = ago(3)
    st.write(pg)
    rows = page.recent()
    assert [r["text"] for r in rows] == ["Likes tea", "Works at Acme"]
    assert page.delete(rows[0]["id"]) == f"deleted {rows[0]['id']}"
    assert [r["text"] for r in page.recent()] == ["Works at Acme"]
    with pytest.raises(page.Refused, match="no saved fact"):
        page.delete(rows[0]["id"])


def test_core_shows_pinned_first_what_is_in_the_prompt_and_what_aged(st):
    st.save("Old fact", "core")
    st.save("New fact", "core")
    st.save("Name is Sam", "core", pinned=True)
    age_fact(st, "core.md", "Old fact", saved=ago(200))
    rows = page.core_facts()
    assert [(r["text"], r["pinned"], r["in_prompt"], r["aged"]) for r in rows] == [
        ("Name is Sam", True, True, False), ("Old fact", False, False, True), ("New fact", False, True, False)]
    old = rows[1]["id"]
    assert page.pin(old) == f"pinned {old}"
    assert {r["text"] for r in page.core_facts() if r["in_prompt"]} == {"Name is Sam", "Old fact", "New fact"}
    assert page.pin(old, False) == f"unpinned {old}"
    assert [r["in_prompt"] for r in page.core_facts() if r["id"] == old] == [False]


def test_open_folder_needs_the_folder(monkeypatch, st):
    with pytest.raises(page.Refused, match="isn't there"):
        page.open_folder()
    st.save("Likes tea", "prefs")
    started = []
    monkeypatch.setattr(page.shutil, "which", lambda name: "/usr/bin/xdg-open")
    monkeypatch.setattr(page.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    assert page.open_folder().startswith("opened")
    assert started == [["/usr/bin/xdg-open", str(memory.ROOT)]]


# --- the daemon: history, the socket, when extraction runs ---------------------------------------------

class _Daemon(daemon.Daemon):
    def __init__(self, tmp_path):
        self.settings = settings.load()
        self._memory_seen = memory.state()
        self.loop = None
        self.brain = types.SimpleNamespace(starts_fresh=False)


def test_history_tags_exchanges_had_with_memory_on(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "STATE_DIR", tmp_path)
    d = _Daemon(tmp_path)
    gen = d._memory_seen[1]
    d._history({"source": "voice", "transcript": "hi", "reply": "Hello."})
    d._history({"source": "voice", "transcript": "hi", "reply": "(cancelled)"})
    d._history({"source": "forget", "transcript": "", "reply": "(fresh conversation)"})
    d._memory_seen = (False, 0)
    d._history({"source": "voice", "transcript": "off now", "reply": "Okay."})
    lines = [json.loads(x) for x in (tmp_path / "history.jsonl").read_text().splitlines()]
    assert [x.get("memory") for x in lines] == [gen, None, None, None]
    assert lines[3] == {"source": "voice", "transcript": "off now", "reply": "Okay."}     # as it was


def test_the_socket_memory_commands(tmp_path, st):
    saved = st.save("Likes tea", "core")

    async def go():
        d = _Daemon(tmp_path)
        d.loop = asyncio.get_running_loop()
        out = {}
        out["status"] = json.loads(await d.command("memory status"))
        out["core"] = json.loads(await d.command("memory core"))
        out["pin"] = await d.command(f"memory pin {saved.id}")
        out["unpin"] = await d.command(f"memory unpin {saved.id}")
        out["recent"] = json.loads(await d.command("memory recent 5"))
        out["folder"] = await d.command("memory folder")
        out["set"] = await d.command("memory set extract off")
        out["bad set"] = await d.command("memory set volume off")
        out["missing"] = await d.command("memory delete ffffff")
        out["delete"] = await d.command(f"memory delete {saved.id}")
        out["nothing"] = await d.command("memory")
        return d, out
    d, out = asyncio.run(go())
    assert out["status"]["enabled"] is True and out["status"]["facts"] == 1
    assert [r["text"] for r in out["core"]] == ["Likes tea"]
    assert (out["pin"], out["unpin"]) == (f"pinned {saved.id}", f"unpinned {saved.id}")
    assert out["recent"] == [] and out["folder"] == str(memory.ROOT)
    assert out["set"] == "memory.extract off" and d.settings["memory.extract"] is False
    assert settings.load()["memory.extract"] is False
    assert out["bad set"].startswith("usage: memory set")
    assert out["missing"].startswith("error: no saved fact")
    assert out["delete"] == f"deleted {saved.id}" and st.facts() == []
    assert out["nothing"] == daemon.Daemon.MEMORY_USAGE


def test_extraction_starts_after_the_idle_wait_and_on_a_fresh_conversation(tmp_path, monkeypatch):
    rounds = []
    monkeypatch.setattr(extract, "run", lambda brain=None, **kw: rounds.append(brain) or 0)

    async def go():
        d = _Daemon(tmp_path)
        loop = asyncio.get_running_loop()
        d.loop = loop
        later = []
        monkeypatch.setattr(loop, "call_later", lambda delay, fn: later.append((delay, fn)) or
                            types.SimpleNamespace(cancel=lambda: None))
        d._extract_later()
        assert [delay for delay, _ in later] == [daemon.EXTRACT_IDLE]
        later[0][1]()                            # the wait ran out
        await d._extracting
        d._extract_now()                         # a fresh conversation
        await d._extracting
        settings.save({"memory.extract": False})
        d._extract_now()
        await asyncio.sleep(0)
    asyncio.run(go())
    assert len(rounds) == 2


def test_with_memory_off_no_extraction_starts(tmp_path, monkeypatch):
    memory.switch(False)
    rounds = []
    monkeypatch.setattr(extract, "run", lambda brain=None, **kw: rounds.append(brain) or 0)

    async def go():
        d = _Daemon(tmp_path)
        d.loop = asyncio.get_running_loop()
        d._extract_now()
        await asyncio.sleep(0)
        return d
    d = asyncio.run(go())
    assert rounds == [] and d._extracting is None
    assert not memory.ROOT.exists()
