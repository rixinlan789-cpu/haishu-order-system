from pathlib import Path
import os, subprocess, webbrowser, time, sys, urllib.request

root = Path(__file__).resolve().parent
roster = "--roster" in sys.argv
data = root / "private"
if roster:
    data = data / "roster"
    if not (data / "haishu.sqlite3").is_file() or not (data / "local.env").is_file():
        raise RuntimeError("Missing roster database or configuration")
    os.environ.update(HAISHU_DATA=str(data), PORT="8878", DEMO="0")
url = "http://127.0.0.1:8878/" if roster else "http://127.0.0.1:8876/"


def alive():
    try:
        with urllib.request.urlopen(url + "api/boot", timeout=2) as r:
            return b'"signed"' in r.read()
    except OSError:
        return False


if not alive():
    for step in ["migrate", "initlocal"]:
        subprocess.run([sys.executable, "manage.py", step], cwd=root, check=True)
    with (data / "server.log").open("a", encoding="utf8") as log:
        p = subprocess.Popen(
            [sys.executable, "server.py"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    (data / "server.pid").write_text(str(p.pid))
    for _ in range(40):
        if alive():
            break
        time.sleep(0.3)
    if not alive():
        raise RuntimeError("See server.log in data directory")
print(url)
if "--no-open" not in sys.argv:
    webbrowser.open(url)
