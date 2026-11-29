"""Memory off (memory.enabled = false, and always on macOS) is Auren as it was before memory: the same system
prompt byte for byte, the same tools in the same order, and nothing read or written in the memory folder.

How this is checked without a copy of the old code: the prompt is built from parts, and memory adds exactly
one part (prompt.memory()), so the prompt with memory off must equal the parts that were there before
joined the same way, and the prompt with memory on must be that same text with only the memory block put in.
The memory tools are registered after every other tool, so leaving them out gives the old list in its old
order; and each one, called anyway, must answer that memory is off without touching a file."""

import pytest

from auren import config, memory, server, settings, tools
from auren.brain import prompt
from auren.memory import store as store_module
from auren.tools import Runtime

STATIC = "# Static context\n\nThe machine: a test box."


@pytest.fixture
def parts(tmp_path, monkeypatch):
    """The user's own instructions and a routine, so every part of the prompt is there."""
    (tmp_path / "instructions.md").write_text("Call me captain.\n")
    (tmp_path / "routines").mkdir()
    (tmp_path / "routines/morning.md").write_text("# Morning\n\nOpen the calendar.\n")
    monkeypatch.setattr(prompt, "INSTRUCTIONS", tmp_path / "instructions.md")
    monkeypatch.setattr(prompt, "ROUTINES_DIR", tmp_path / "routines")


def off():
    settings.CONFIG_FILE.write_text("[memory]\nenabled = false\n")
    assert not memory.enabled()


def before_memory(active=None) -> str:
    """The system prompt as it was built before memory."""
    return "\n\n".join(x for x in (prompt.rules(active), STATIC, prompt.user_instructions(), prompt.routines()) if x)


def saved_facts():
    st = memory.open_store()
    st.save("Name is Sam", "core", pinned=True)
    st.save("Uses Zen for work", "prefs")
    st.save("hunter22", "secrets", "router")


@pytest.mark.parametrize("active", [None, {"herdr", "browser"}])
def test_the_prompt_is_what_it_was_before_memory(parts, active):
    saved_facts()                                  # even with things saved: off means none of it is used
    off()
    got = prompt.system_prompt(STATIC, active)
    assert got == before_memory(active)
    for word in ("Memory", "memory_", "Sam", "Zen", "hunter22"):
        assert word not in got.replace("Call me captain", "")


def test_on_adds_only_the_memory_block(parts):
    saved_facts()
    on = prompt.system_prompt(STATIC)
    block = prompt.memory()
    assert block.startswith("# Memory") and "- Name is Sam" in block and "hunter22" not in block
    assert on.replace(block + "\n\n", "", 1) == before_memory()
    off()
    assert prompt.system_prompt(STATIC) == before_memory()


def test_macos_is_off_whatever_the_setting(parts, monkeypatch):
    monkeypatch.setattr(config, "MAC", True)
    assert not memory.enabled()
    assert prompt.system_prompt(STATIC) == before_memory()
    assert not any(n in memory.TOOLS for n in Runtime(config.TOOLS_SOCKET).offered())


def test_the_tools_are_the_ones_before_memory_in_the_same_order(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SOCKET", str(tmp_path / "no-daemon.sock"))   # never the running daemon's
    names = list(tools.TOOLS)
    first = min(names.index(n) for n in memory.TOOLS)
    assert set(names[first:]) == memory.TOOLS     # registered last: the others keep their places
    rt = Runtime(tmp_path / "tools.sock")
    with_memory = rt.offered()
    assert memory.TOOLS <= set(with_memory)
    off()
    assert rt.offered() == [n for n in with_memory if n not in memory.TOOLS]
    assert server.offered() == [n for n in tools.TOOLS if n not in memory.TOOLS]   # no daemon: its own list


@pytest.mark.parametrize("name,args", [
    ("memory_search", {"words": "sister"}), ("memory_secret", {"name": "router"}),
    ("memory_save", {"text": "Likes tea"}), ("memory_forget", {"what": "tea"}), ("memory_pin", {"what": "tea"}),
])
def test_a_memory_tool_called_anyway_does_nothing(tmp_path, name, args):
    off()
    out = Runtime(tmp_path / "tools.sock").call("daemon", name, args)
    assert out == [memory.OFF]
    assert not memory.ROOT.exists()


def test_nothing_is_created_and_no_index_is_built(tmp_path, parts, monkeypatch):
    off()
    writes = []
    monkeypatch.setattr(store_module.Store, "write", lambda self, page: writes.append(page))
    prompt.system_prompt(STATIC)
    rt = Runtime(tmp_path / "tools.sock")
    rt.offered()
    for name in memory.TOOLS:
        rt.call("daemon", name, {"words": "x"} if name == "memory_search" else
                {"name": "x"} if name == "memory_secret" else {"text": "x"} if name == "memory_save" else {"what": "x"})
    assert not writes and not memory.ROOT.exists()
    assert not (memory.ROOT / "index.sqlite").exists()


def test_with_memory_on_and_nothing_saved_no_folder_is_made_either(parts):
    assert memory.enabled()
    assert "- Nothing saved yet." in prompt.system_prompt(STATIC)
    assert not memory.ROOT.exists()                # reading the core doesn't create the folder
