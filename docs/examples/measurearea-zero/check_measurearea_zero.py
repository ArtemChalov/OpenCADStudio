"""Run with Python 3 and the path to OpenCADStudio. Put measurearea-zero.dxf beside this file."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid


def check(exe, lang, folder):
    env = os.environ.copy()
    for name in ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_CONFIG_HOME",
                 "OCS_PLUGINS_DIR", "OCS_BUNDLED_PLUGINS_DIR"):
        (folder / name).mkdir()
        env[name] = str(folder / name)
    for name in ("APPDATA", "XDG_CONFIG_HOME"):
        profile = folder / name / "OpenCADStudio"
        profile.mkdir()
        settings = {"language": lang, "check_updates_at_startup": False}
        (profile / "settings.json").write_text(json.dumps({"settings": settings}), encoding="utf-8")
    drawing = folder / "test.dxf"
    shutil.copyfile(Path(__file__).with_name("measurearea-zero.dxf"), drawing)
    with subprocess.Popen([str(exe), "--serve"], cwd=folder, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
        def send(op, **params):
            proc.stdin.write(json.dumps(dict(op=op, **params)) + "\n")
            proc.stdin.flush()
            reply = json.loads(proc.stdout.readline())
            if not reply["ok"]:
                raise RuntimeError(f"{op}: {reply.get('error')}")
            return reply

        def command(op, **params):
            return send(op, protocol=1, document_id=doc, request_id=uuid.uuid4().hex, **params)

        def click():
            command("pointer", events=[{"move_world": [2000, 1500, 0]}])
            command("pointer", events=[{"press": "left"}, {"release": "left"}])

        def report(stage, count):
            entries = send("history", protocol=1)["entries"]
            text = next(e["text"] for e in reversed(entries) if e["kind"] == "Output")
            print(lang, stage, text, sep=" | ")
            numbers = re.findall(r"-?\d+(?:[.,]\d+)?", text)
            values = [float(v.replace(",", ".")) for v in numbers]
            if values != [count, count * 12000000, count * 14000]:
                raise RuntimeError(f"Unexpected totals: {text}")
            return count == 0 and any(v.startswith("-") for v in numbers)

        try:
            if not json.loads(proc.stdout.readline()).get("ready"):
                raise RuntimeError("Editor did not start")
            send("open", path=str(drawing))
            state = send("state", protocol=1)
            doc = state["document_id"]
            command("action", name="zoom_extents")
            command("start", cmd="MEASUREAREA")
            click()
            report("selected", 1)
            click()
            failures = int(report("second click", 0))
            click()
            report("selected again", 1)
            command("input", kind="token", text="C")
            failures += report("clear", 0)
            command("input", kind="enter")
            failures += report("enter", 0)
            end = send("state", protocol=1)
            if end.get("command") or end["geometry_revision"] != state["geometry_revision"]:
                raise RuntimeError("Unexpected change to command or drawing")
            return failures
        finally:
            proc.stdin.close()
            proc.wait(timeout=30)


if __name__ == "__main__":
    failures = 0
    for language in ("en-US", "ru-RU"):
        with tempfile.TemporaryDirectory() as work:
            failures += check(Path(sys.argv[1]).resolve(), language, Path(work))
    print("Negative zero results:", failures, "of 6")
    sys.exit(1 if failures else 0)
