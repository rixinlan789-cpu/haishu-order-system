"""Encrypted portable application snapshots; restore only to empty databases."""

from .domain import *
from django.apps import apps
from django.core import serializers
from django.db import connection, transaction
from django.core.management.color import no_style
from django.contrib.sessions.models import Session
from pathlib import Path
import io, os, zipfile, json, logging, secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def models():
    return [
        x
        for x in apps.get_app_config("core").get_models()
        if x not in [DeviceCode, ServiceState]
    ]


def cipher():
    raw = os.environ.get("BACKUP_KEY", "")
    if settings.LIVE:
        must(len(raw) >= 40 and raw != settings.SECRET_KEY, "请单独设置备份密钥")
    return AESGCM(sha256(("hs.v1:" + (raw or settings.SECRET_KEY)).encode()).digest())


def backups():
    return sorted(
        settings.BACKUP_DIR.glob("*.hsbak"),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )


def healthy():
    s = ServiceState.objects.filter(pk=1).first()
    return bool(
        s and not s.error and s.stamp and (now() - s.stamp).total_seconds() < 150
    )


def status():
    s = ServiceState.objects.filter(pk=1).first() or ServiceState()
    files = backups()
    fmt = "%Y-%m-%d %H:%M:%S"
    return dict(
        ok=healthy(),
        stamp=s.stamp.astimezone(TZ).strftime(fmt) if s.stamp else "",
        db=connection.vendor,
        error=s.error,
        queued=s.queued,
        count=len(files),
        last=datetime.fromtimestamp(files[0].stat().st_mtime, TZ).strftime(fmt)
        if files
        else "",
    )


def make_backup(label="manual"):
    must(re.fullmatch(r"[0-9A-Za-z-]+", label), "备份名称无效")
    dest = settings.BACKUP_DIR
    dest.mkdir(exist_ok=True, parents=True, mode=0o700)
    out = io.BytesIO()
    with transaction.atomic(), zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        Config.objects.select_for_update().get()
        z.writestr("key", phash("restore-key"))
        for cls in models():
            z.writestr(
                cls.__name__ + ".json",
                serializers.serialize("json", cls.objects.order_by("pk")),
            )
        for p in (settings.DATA / "photos").glob("*.jpg"):
            if re.fullmatch("[a-f0-9]{64}\\.jpg", p.name):
                z.write(p, "photos/" + p.name)
    nonce = secrets.token_bytes(12)
    target = dest / (label + ".hsbak")
    tmp = dest / (label + "-" + secrets.token_hex(6) + ".tmp")
    tmp.write_bytes(nonce + cipher().encrypt(nonce, out.getvalue(), b"haishu-1"))
    tmp.replace(target)
    return target


def restore(path):
    buf = Path(path).read_bytes()
    content = cipher().decrypt(buf[:12], buf[12:], b"haishu-1")
    with zipfile.ZipFile(io.BytesIO(content)) as z, transaction.atomic():
        must(z.read("key").decode() == phash("restore-key"), "需原应用密钥")
        must(
            not any(c.objects.exists() for c in models())
            and not Session.objects.exists(),
            "只能恢复到空库",
        )
        for cls in models():
            for x in serializers.deserialize("json", z.read(cls.__name__ + ".json")):
                x.save()
        for c in Closing.objects.all():
            must(sha256(c.archive).hexdigest() == c.digest, "归档不完整")
        with connection.cursor() as cur:
            for sql in connection.ops.sequence_reset_sql(no_style(), models()):
                cur.execute(sql)
        folder = settings.DATA / "photos"
        folder.mkdir(exist_ok=True)
        for name in z.namelist():
            if name.startswith("photos/"):
                raw = z.read(name)
                must(
                    name == "photos/" + sha256(raw).hexdigest() + ".jpg", "照片校验失败"
                )
                (settings.DATA / name).write_bytes(raw)


def cycle():
    with transaction.atomic():
        tick()
        s, _ = ServiceState.objects.get_or_create(pk=1)
    stamp = now()
    due = (stamp - timedelta(hours=2)).strftime("%Y%m%d")
    labels = ["daily-" + due] + [
        "close-" + c.month + "-" + str(c.version)
        for c in Closing.objects.only("month", "version")
    ]
    if s.queued:
        labels.append("manual-" + stamp.strftime("%Y%m%d-%H%M%S"))
    for label in labels:
        if not (settings.BACKUP_DIR / (label + ".hsbak")).exists():
            make_backup(label)
    if not s.stamp or s.stamp.astimezone(TZ).date() != stamp.date():
        for f in backups():
            if (
                f.name.startswith(("daily-", "manual-"))
                and f.stat().st_mtime < (stamp - timedelta(days=30)).timestamp()
            ):
                f.unlink()
        Session.objects.filter(expire_date__lt=stamp).delete()
        DeviceCode.objects.filter(expires__lt=stamp).delete()
        LoginEvent.objects.filter(at__lt=stamp - timedelta(days=90)).delete()
    (settings.DATA / "heartbeat").touch()
    ServiceState.objects.filter(pk=1).update(
        stamp=stamp, error="", **({"queued": False} if s.queued else {})
    )
