"""Bootstrap isolated local profiles without copying existing credentials."""
import argparse
import ipaddress
import os
import secrets
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
parser = argparse.ArgumentParser()
parser.add_argument("--mode", choices=["demo","roster","pilot"], default="demo")
parser.add_argument("--lan", help="Private IPv4 interface with subnet prefix")
parser.add_argument("--import-dir", type=Path)
args = parser.parse_args()
if any(os.getenv(k) for k in ("PGHOST","HAISHU_LIVE","HAISHU_DATA","DJANGO_SETTINGS_MODULE","SECRET_KEY","DEMO","ADMIN1","ADMIN2","PASS1","PASS2","PILOT_HOST","PILOT_NET")):
    parser.error("Start from a clean local shell without database or application settings")
if args.import_dir and args.mode=="demo":
    parser.error("Choose roster or pilot for import")
base = root/"private"
(base/"temp").mkdir(parents=True, exist_ok=True)
folder = base if args.mode=="demo" else base/args.mode

def configure(path, demo, extra=""):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = path/"local.env"
    if env.exists():
        return
    if (path/"haishu.sqlite3").exists():
        raise RuntimeError("Restore the original local.env before opening this database")
    with env.open("x",encoding="utf8") as stream:
        env.chmod(0o600)
        stream.write(f"SECRET_KEY={secrets.token_hex(48)}\nDEMO={int(demo)}\n")
        for i, user in enumerate(("root","office"),1):
            stream.write(f"ADMIN{i}={user}\nPASS{i}=Aa9-{secrets.token_hex(16)}\n")
        stream.write(extra)

extra=""
if args.mode=="pilot" and not (folder/"local.env").exists():
    if not args.lan or "/" not in args.lan:
        parser.error("First pilot setup requires --lan IP/prefix")
    addr=ipaddress.IPv4Interface(args.lan)
    if not any(addr.network.subnet_of(ipaddress.ip_network(n)) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        parser.error("Use a private office subnet")
    extra=f"PILOT_HOST={addr.ip}\nPILOT_NET={addr.network}\n"
configure(folder,args.mode=="demo",extra)
if args.mode=="demo":
    configure(base/"browserdata",True)
def manage(*cmd):
    subprocess.run([sys.executable,"manage.py",*cmd],env=dict(os.environ,HAISHU_DATA=str(folder)),check=True)
manage("migrate","--noinput")
manage("initlocal")
if args.import_dir:
    manage("transfer_roster","import",str(args.import_dir.resolve()))
print("Initial credentials:",folder/"local.env")
