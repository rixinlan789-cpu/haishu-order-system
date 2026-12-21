from django.core.management.base import BaseCommand, CommandError
from django.core.checks import run_checks, WARNING
from core.operations import cipher, settings
from django.db import connection
from pathlib import Path
import os, secrets, ipaddress


class Command(BaseCommand):
    def handle(self, **opts):
        if not settings.LIVE:
            raise CommandError("正式模式未启用")
        ipaddress.ip_address(os.environ["PROXY_IP"])
        cipher()
        checks = run_checks(include_deployment_checks=True)
        for c in checks:
            if c.level >= WARNING:
                self.stderr.write(str(c))
                if c.id not in ("security.W005", "security.W021"):
                    raise CommandError("部署检查未通过")
        if connection.vendor != "postgresql":
            raise CommandError("需要 PostgreSQL")
        connection.ensure_connection()
        for folder in (settings.DATA, settings.BACKUP_DIR):
            folder.mkdir(parents=True, exist_ok=True)
            f = folder / ("check-" + secrets.token_hex(12))
            with f.open("xb") as w:
                w.write(b"test")
            f.unlink()
        self.stdout.write("Preflight OK. HSTS applies only to this host, no preload.")
