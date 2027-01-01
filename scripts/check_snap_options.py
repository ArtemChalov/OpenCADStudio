"""Compare spelled-out point options with their button keywords in two UI languages.

Usage: python check_snap_options.py /path/to/OpenCADStudio
Uses temporary drawings and profiles. Requires Python 3 and ezdxf.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

import ezdxf


# Each row is a path to the exact prompt, the word to test and the button
# keyword for that step. "Draw" can persist between HATCH commands.
CASES = [
    ("ELLIPSE", "CENTER", "C"),
    ("ELLIPSE A", "CENTER", "C"),
    ("ELLIPSE_ARC", "CENTER", "C"),
    ("ARC", "CENTER", "C"),
    ("ARC 0,0", "CENTER", "C"),
    ("ARC 0,0", "END", "E"),
    ("PLINE 0,0 A", "CENTER", "CE"),
    ("PLINE 0,0 A A 60", "CENTER", "CE"),
    ("BOX", "CENTER", "C"),
    ("WEDGE", "CENTER", "C"),
    ("CYLINDER E", "CENTER", "C"),
    ("CONE E", "CENTER", "C"),
    ("BREAKLINE", "EXTENSION", "E"),
    ("NCOPY S", "INSERT", "I"),
    ("HATCH DRAW 0,0 A", "CENTER", "CE"),
    ("-HATCH DRAW 0,0 A", "CENTER", "CE"),
    ("BHATCH DRAW 0,0 A", "CENTER", "CE"),
    ("GRADIENT DRAW 0,0 A", "CENTER", "CE"),
    ("DIST 0,0 M A", "CENTER", "CE"),
    ("MEASUREGEOM D 0,0 M A", "CENTER", "CE"),
    ("MEASUREGEOM AR 0,0 A", "CENTER", "CE"),
    ("MEASUREGEOM V 0,0 A", "CENTER", "CE"),
    ("MEA AR 0,0 A", "CENTER", "CE"),
    ("VPCLIP VIEWPORT ENTER 50,60 A", "CENTER", "CE"),
    ("CLIP VIEWPORT ENTER 50,60 A", "CENTER", "CE"),
]

# Check non-point contexts and option buttons with stable tokens too.
CONTROLS = [
    ("ZOOM", "CENTER", "C"),
    ("TEXT J", "CENTER", "C"),
    ("GEOMCONSTRAINT", "PARALLEL", "PA"),
    ("GEOMCONSTRAINT", "PERPENDICULAR", "P"),
    ("GEOMCONSTRAINT", "TANGENT", "T"),
]

EXTRA = [
    ("ARC", "cEnTeR", "C"),
    ("ARC", "CENTRE", "C"),
    ("ARC 0,0", "_END", "E"),
    ("ELLIPSE", "_CENTER", "C"),
    ("PLINE 0,0 A", "_CEN", "CE"),
    ("BREAKLINE", "EXT", "E"),
    ("NCOPY S", "_INSERT", "I"),
]


def viewport_drawing(path):
    doc = ezdxf.new("R2018")
    sheet = doc.layouts.get("Layout1")
    sheet.page_setup(size=(297, 210), margins=(10, 10, 10, 10))
    vp = sheet.add_viewport(center=(140, 100), size=(200, 120),
                            view_center_point=(0, 0), view_height=100)
    doc.header["$TILEMODE"] = 0
    doc.saveas(path)
    return vp.dxf.handle


@contextmanager
def editor(exe, language):
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        env = os.environ.copy()
        for key in ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_CONFIG_HOME",
                    "OCS_PLUGINS_DIR", "OCS_BUNDLED_PLUGINS_DIR"):
            (folder / key).mkdir()
            env[key] = str(folder / key)
        settings = {"language": language, "check_updates_at_startup": False}
        for key in ("APPDATA", "XDG_CONFIG_HOME"):
            place = folder / key / "OpenCADStudio"
            place.mkdir()
            (place / "settings.json").write_text(json.dumps({"settings": settings}), encoding="utf-8")
        with subprocess.Popen([str(exe), "--serve"], cwd=folder, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
            try:
                if not json.loads(proc.stdout.readline()).get("ready"):
                    raise RuntimeError("Editor did not report ready")
                yield Session(proc, folder)
            finally:
                proc.stdin.close()
                proc.wait(timeout=30)


class Session:
    def __init__(self, proc, folder):
        self.proc = proc
        self.drawing = folder / "test.dxf"
        self.viewport = viewport_drawing(self.drawing)

    def send(self, op, **params):
        self.proc.stdin.write(json.dumps(dict(op=op, **params)) + "\n")
        self.proc.stdin.flush()
        result = json.loads(self.proc.stdout.readline())
        if not result["ok"]:
            raise ValueError(f"{op} {result.get('error')}")
        return result

    def command(self, op, **params):
        result = self.send(op, protocol=1, document_id=self.doc,
                           request_id=uuid.uuid4().hex, **params)
        return result["state"].get("command")

    def exercise(self, path, word):
        if "VIEWPORT" in path:
            self.send("open", path=str(self.drawing))
        else:
            self.send("new")
        self.doc = self.send("state", protocol=1)["document_id"]
        name, *steps = path.split()
        try:
            state = self.command("start", cmd=name)
            for item in steps:
                if item == "VIEWPORT":
                    state = self.command("input", kind="entity", handle=self.viewport, point=[40, 100, 0])
                elif item == "ENTER":
                    state = self.command("input", kind="enter")
                elif "," in item:
                    x, y = map(float, item.split(","))
                    state = self.command("input", kind="point", point=[x, y, 0])
                elif item == "DRAW":
                    if any(opt["keyword"] == "D" for opt in state["options"]):
                        state = self.command("input", kind="token", text="D")
                else:
                    state = self.command("input", kind="token", text=item)
            before = state["prompt"]
            after = self.command("input", kind="token", text=word)
            return before, (after["name"], after["prompt"]) if after else ("", "")
        finally:
            try:
                self.command("cancel")
            except ValueError:
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", type=Path)
    exe = parser.parse_args().editor.resolve()
    failures = 0
    for language in ("en-US", "ru-RU"):
        with editor(exe, language) as session:
            for title, cases in [("full words", CASES), ("controls", CONTROLS), ("other forms", EXTRA)]:
                count = 0
                for path, word, key in cases:
                    try:
                        before, expected = session.exercise(path, key)
                        if before == expected[1]:
                            raise ValueError(f"short option {key} did not advance")
                        if path == "ELLIPSE" and ("Укажите" in before) != (language == "ru-RU"):
                            raise RuntimeError("The chosen UI language was not loaded")
                        start, actual = session.exercise(path, word)
                        # GEOMCONSTRAINT remembers the previous answer in its first prompt.
                        if (path == "GEOMCONSTRAINT" or start == before) and actual == expected:
                            count += 1
                            continue
                        print(language, path, word, "got", actual, "expected", expected)
                    except ValueError as exc:
                        print(language, path, word, exc)
                print(language, title, count, "/", len(cases))
                failures += len(cases) - count
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
