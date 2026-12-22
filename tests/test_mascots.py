"""Every mascot folder is offered everywhere a mascot can be picked or drawn (docs/mascot.md, Making a mascot)."""
import re
from pathlib import Path

import pytest

from auren.mac import settings_window
from auren.voice import VOICES

REPO = Path(__file__).resolve().parents[1]
CHARACTERS = REPO / "mascot/mascots"
KINDS = sorted(d.name for d in CHARACTERS.iterdir() if d.is_dir() and d.name != "common")


def _read(path):
    return (REPO / path).read_text()


def _picker(path):
    """The rows of a QML `mascots` list, by kind."""
    rows = re.findall(r'\{ (kind: "\w+", name: .*) \}', _read(path))
    rows = [dict(re.findall(r'(\w+): "([^"]*)"', row)) for row in rows]
    return {row["kind"]: row for row in rows}


@pytest.mark.parametrize("kind", KINDS)
def test_a_mascot_is_drawn_everywhere(kind):
    name = kind.capitalize()
    assert (CHARACTERS / kind / f"{name}.qml").is_file()
    for path in ("mascot/shell.qml", "mascot/mac.qml", "mascot/mac-window.qml", "mascot/gallery.qml"):
        assert f'import "mascots/{kind}"' in _read(path), path
    for path in ("mascot/shell.qml", "mascot/mac.qml"):
        text = _read(path)
        kinds = re.search(r"readonly property string kind: (\[.*?\])", text).group(1)
        assert f'"{kind}"' in kinds and f"id: {kind}Component; {name} {{" in text, path
    assert f'"{kind}"' in re.search(r"kinds: (\[.*?\])", _read("mascot/gallery.qml")).group(1)
    for part in ("Face", "Hero", "Card"):
        assert f"id: {kind}{part}; {name} {{" in _read("mascot/mac-window.qml")
    assert kind == "auren" or f'kind === "{kind}"' in _read("omarchy-plugin/MiniMascot.qml")   # Auren is the default


def test_the_pickers_agree_on_names_and_voices():
    panel, mac = _picker("omarchy-plugin/Panel.qml"), _picker("mascot/mac-window.qml")
    assert sorted(panel) == sorted(mac) == sorted(settings_window.MASCOTS) == KINDS
    for kind in KINDS:
        voice, hello = settings_window.MASCOTS[kind]
        assert voice in VOICES
        assert panel[kind]["voice"] == mac[kind]["voice"] == voice
        assert panel[kind]["hello"] == hello
        assert panel[kind]["name"] == mac[kind]["name"] == kind.capitalize()


def test_compiled_shaders_are_there_for_every_shader():
    """Qt loads the .qsb files; a shader without one leaves a hole in the mascot."""
    for source in [*CHARACTERS.rglob("*.vert"), *CHARACTERS.rglob("*.frag")]:
        assert source.with_name(source.name + ".qsb").is_file(), source
    for qml in CHARACTERS.rglob("*.qml"):
        for name in re.findall(r'"([\w./-]+\.(?:qsb|png))"', qml.read_text()):
            assert (qml.parent / name).is_file(), f"{qml.name} uses {name}"
