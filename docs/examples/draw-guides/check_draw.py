"""Replay the non-tangent cases in a fresh OCS profile and check the DXF output."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import uuid

import ezdxf


def geometry(path):
    result = {"LINE": [], "PLINE": [], "CIRCLE": []}
    for entity in ezdxf.readfile(path).modelspace():
        kind = entity.dxftype()
        if kind == "LINE":
            row = [*entity.dxf.start, *entity.dxf.end]
        elif kind == "LWPOLYLINE":
            kind = "PLINE"
            row = [int(entity.closed)]
            for vertex in entity.get_points("xyb"):
                row.extend(float(coord) for coord in vertex)
        elif kind == "CIRCLE":
            row = [*entity.dxf.center, entity.dxf.radius]
        else:
            raise ValueError(f"Unexpected entity {kind}")
        result[kind].append(row)
    return result


def replay(send, direct, typed, path):
    send("new")
    doc = send("state", protocol=1)["document_id"]

    def command(op, **params):
        reply = send(op, protocol=1, document_id=doc, request_id=uuid.uuid4().hex, **params)
        return reply["state"]["command"]

    def draw(cmd, args):
        state = command("start", cmd=cmd)
        for token in args.split():
            if state is None:
                raise RuntimeError(f"{cmd} stopped before {token}")
            if token == "ENTER":
                state = command("input", kind="enter")
            elif "," in token and not typed:
                x, y = map(float, token.split(","))
                state = command("input", kind="point", point=[x, y, 0.0])
            else:
                state = command("input", kind="token", text=token)
        if state is not None:
            raise RuntimeError(f"{cmd} still active after {args}")

    draw("LINE", "40,40 100,40 100,80 U 100,100 C")
    draw("PLINE", "200,40 260,40 260,80 U 260,100 C")
    draw("PLINE", "360,40 420,40 A 480,100 L 520,100 ENTER")
    draw("LINE", "600,40 660,40 ENTER")
    draw("LINE", "ENTER 680,100 ENTER")
    for kind, args in [
        ("", "80,210 50"),
        ("CD", "240,210 100"),
        ("CD", "400,210 440,240"),
        ("2P", "520,180 600,240"),
        ("3P", "680,180 760,180 720,260"),
        ("", "880,210 920,240"),
    ]:
        if direct and kind:
            draw("CIRCLE_" + kind, args)
        elif kind == "CD":
            draw("CIRCLE", args.replace(" ", " D ", 1))
        else:
            draw("CIRCLE", kind + " " + args)

    # Reference lines used by the two native tangent selection tests.
    for pair in [
        "40,300 40,400", "40,300 170,300",
        "250,300 250,390", "250,300 370,300", "370,300 250,390",
    ]:
        draw("LINE", pair + " ENTER")
    send("save", path=str(path))
    return geometry(path)


def compare(actual, expected):
    errors = 0
    for kind, rows in expected.items():
        got = actual[kind]
        if len(got) != len(rows):
            print(f"{kind} count {len(got)}, expected {len(rows)}")
            errors += 1
        for index, (a, b) in enumerate(zip(got, rows), 1):
            if len(a) != len(b) or math.dist(a, b) > 1e-7:
                print(f"{kind} #{index} {a}, expected {b}")
                errors += 1
    return errors


def run(exe, folder):
    env = os.environ.copy()
    for key in ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                "XDG_DATA_HOME", "OCS_PLUGINS_DIR", "OCS_BUNDLED_PLUGINS_DIR"):
        (folder / key).mkdir()
        env[key] = str(folder / key)
    env.pop("OCS_API_TOKEN", None)
    for key in ("APPDATA", "XDG_CONFIG_HOME"):
        config = folder / key / "OpenCADStudio"
        config.mkdir()
        (config / "settings.json").write_text('{"language":"en-US"}', encoding="utf-8")

    reference = Path(__file__).with_name("reference.json")
    expected = json.loads(reference.read_text(encoding="utf-8"))
    # The last two circles require tangent object picks, exercised in circle.rs.
    expected["CIRCLE"] = expected["CIRCLE"][:-2]
    count = sum(map(len, expected.values()))
    failures = 0
    with subprocess.Popen([str(exe), "--serve"], cwd=exe.parent, env=env, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
        def send(op, **params):
            proc.stdin.write(json.dumps(dict(op=op, **params)) + "\n")
            proc.stdin.flush()
            reply = json.loads(proc.stdout.readline())
            if not reply.get("ok"):
                raise RuntimeError(f"{op} failed: {reply.get('error')}")
            return reply

        try:
            if not json.loads(proc.stdout.readline()).get("ready"):
                raise RuntimeError("OCS failed to start")
            for direct in (False, True):
                for typed in (False, True):
                    label = ("direct" if direct else "options") + ("-typed" if typed else "-points")
                    errors = compare(replay(send, direct, typed, folder / f"{label}.dxf"), expected)
                    print(f"{label}  entities={count}  errors={errors}")
                    failures += errors
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=45)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    if proc.returncode or failures:
        raise SystemExit(f"OCS exit {proc.returncode}, {failures} comparison errors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    with TemporaryDirectory() as temp:
        run(parser.parse_args().executable.resolve(strict=True), Path(temp))
