"""Replay the 17 ARC cases in arc-comparison.dxf using an isolated --serve session."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

import ezdxf


# Each entry lists the tokens after ARC. Direct ribbon commands skip the keywords.
# Case 11 is two consecutive continuations after the same seed line.
CASES = [
    ("3P",  "150,100 130,140 100,150"),
    ("SCE", "350,100 C 300,100 300,150"),
    ("SCA", "550,100 C 500,100 A 90"),
    ("SCL", "750,100 C 700,100 L 80"),
    ("SEA", "150,300 E 100,350 A 90"),
    ("SED", "350,300 E 300,350 D 350,330"),
    ("SER", "550,300 E 500,350 R 50"),
    ("CSE", "C 700,300 750,300 700,350"),
    ("CSA", "C 100,500 150,500 A 90"),
    ("CSL", "C 300,500 350,500 L 80"),
    ("CONT", "ENTER 500,550"),
    ("CONT", "ENTER 450,500"),
    ("SED", "750,500 E 700,550 D 90"),
    ("SCA", "150,700 C 100,700 A -90"),
    ("SCL", "350,700 C 300,700 L -80"),
    ("SEA", "550,700 E 500,750 A -90"),
    ("SER", "750,700 E 700,750 R -50"),
]


def samples(arc):
    a = arc.dxf.start_angle
    sweep = (arc.dxf.end_angle - a) % 360
    return list(arc.vertices(a + sweep * i / 100 for i in range(101)))


def deviation(reference, result):
    a, b = samples(reference), samples(result)
    return min(max(p.distance(q) for p, q in zip(a, order)) for order in (b, b[::-1]))


def replay(proc, folder, direct, typed):
    def send(op, **params):
        proc.stdin.write(json.dumps(dict(op=op, **params)) + "\n")
        proc.stdin.flush()
        result = json.loads(proc.stdout.readline())
        if not result["ok"]:
            raise RuntimeError((op, params, result.get("error")))
        return result

    def command(op, **params):
        result = send(op, protocol=1, document_id=doc, request_id=uuid.uuid4().hex, **params)
        return result["state"]["command"]

    def draw(name, tokens):
        state = command("start", cmd=name)
        for token in tokens:
            if state is None:
                raise RuntimeError(f"{name} stopped before {token}")
            if token == "ENTER":
                state = command("input", kind="enter")
            elif "," in token and not typed:
                x, y = map(float, token.split(","))
                state = command("input", kind="point", point=[x, y, 0])
            else:
                state = command("input", kind="token", text=token)
        if state is not None:
            raise RuntimeError(f"{name} expected more input after {tokens}")

    send("new")
    doc = send("state", protocol=1)["document_id"]
    for i, (method, row) in enumerate(CASES):
        if i == 10:
            draw("LINE", ["550,445", "550,500", "ENTER"])
        if direct:
            draw("ARC_" + method, [word for word in row.split() if not word.isalpha()])
        else:
            draw("ARC", row.split())
    path = folder / f"result-{direct}-{typed}.dxf"
    send("save", path=str(path))
    return list(ezdxf.readfile(path).modelspace().query("ARC"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("editor", type=Path, help="Path to the Open CAD Studio executable")
    args = parser.parse_args()
    drawing = ezdxf.readfile(Path(__file__).with_name("arc-comparison.dxf"))
    reference = [a for a in drawing.modelspace().query("ARC") if a.dxf.layer == "AutoCAD"]
    if len(reference) != len(CASES):
        raise ValueError("Unexpected arc count on the AutoCAD layer")
    worst = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        env = os.environ.copy()
        for key in ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_CONFIG_HOME",
                    "OCS_PLUGINS_DIR", "OCS_BUNDLED_PLUGINS_DIR"):
            (folder / key).mkdir()
            env[key] = str(folder / key)
        with subprocess.Popen([str(args.editor.resolve()), "--serve"], cwd=folder, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
            try:
                if not json.loads(proc.stdout.readline()).get("ready"):
                    raise RuntimeError("Editor did not report ready")
                for typed in (False, True):
                    for direct in (False, True):
                        arcs = replay(proc, folder, direct, typed)
                        if len(arcs) != len(reference):
                            raise RuntimeError(f"Expected {len(reference)} arcs, got {len(arcs)}")
                        errors = [deviation(a, b) for a, b in zip(reference, arcs)]
                        print("ARC_*" if direct else "ARC", "typed" if typed else "point",
                              len(arcs), "arcs, max deviation", max(errors))
                        worst = max(worst, max(errors))
                        for i, error in enumerate(errors):
                            if error > 1e-7:
                                print("Mismatch", CASES[i], error)
            finally:
                proc.stdin.close()
                proc.wait(timeout=30)
    if worst > 1e-7:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
