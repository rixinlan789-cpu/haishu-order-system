"""Transfer the roster only. Names and phones never enter the release zip."""

from pathlib import Path
import os, secrets, json
from django.core.management.base import BaseCommand
from django.db import transaction
from core.domain import Staff, CRYPT, staff_save, must, settings
from cryptography.fernet import Fernet


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("mode", choices=["export", "import"])
        p.add_argument("folder")

    @transaction.atomic
    def handle(self, mode, folder, **kw):
        dest = Path(folder)
        data = dest / "roster.enc"
        keyfile = dest / "transfer.key"
        if mode == "export":
            must(
                not settings.LIVE and not settings.DEMO and Staff.objects.exists(),
                "仅从本地真实名单库导出",
            )
            dest.mkdir(mode=0o700, parents=True, exist_ok=True)
            must(not data.exists() and not keyfile.exists(), "请选择新目录")
            key = Fernet.generate_key()
            rows = [
                dict(
                    name=s.name,
                    dept=s.dept,
                    payer=s.payer,
                    active=s.active,
                    remark=s.remark,
                    phone=CRYPT.decrypt(s.phones.encode()).decode(),
                )
                for s in Staff.objects.filter(archived=False).order_by("pk")
            ]
            with keyfile.open("xb") as f:
                f.write(key)
            keyfile.chmod(0o600)
            with data.open("xb") as f:
                f.write(Fernet(key).encrypt(json.dumps(rows).encode()))
        else:
            must(not Staff.objects.exists(), "只允许导入空名单")
            rows = json.loads(Fernet(keyfile.read_bytes()).decrypt(data.read_bytes()))
            for r in rows:
                staff_save(r)
        self.stdout.write(
            "total=%d active=%d" % (len(rows), sum(bool(r["active"]) for r in rows))
        )
