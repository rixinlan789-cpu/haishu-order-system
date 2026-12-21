"""Run on the destination host before starting the containers."""
from pathlib import Path
import os,secrets,re,sys
host=sys.argv[1].lower()
if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",host) or host.endswith((".invalid",".example")):raise SystemExit("Enter a real DNS hostname")
os.umask(0o077)
dest=Path(__file__).resolve().parents[1]
with (dest/".env").open("x",encoding="ascii") as f:
    f.write("PUBLIC_HOST="+host+"\nADMIN1=operator\n")
    for name in ("SECRET_KEY","BACKUP_KEY","PGPASSWORD","POSTGRES_PASSWORD","PASS1"):
        f.write(name+"="+secrets.token_urlsafe(48)+"A7\n")
print("Created .env. Keep it private and back it up separately.")

