import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("HAISHU_DATA", BASE / "private"))
DATA.mkdir(parents=True, exist_ok=True)
if (DATA / "local.env").exists():
    for l in (DATA / "local.env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1)
            os.environ.setdefault(k, v)
SECRET_KEY = os.environ["SECRET_KEY"]
DEMO = os.environ.get("DEMO") == "1"
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
TIME_ZONE = "Asia/Shanghai"
USE_TZ = True
LANGUAGE_CODE = "zh-hans"
ROOT_URLCONF = "core.urls"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.sessions", "core"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA / "haishu.sqlite3",
        "OPTIONS": {"timeout": 18, "transaction_mode": "IMMEDIATE"},
    }
}
ROSTER = DATA.resolve() == (BASE / "private/roster").resolve()
SESSION_COOKIE_NAME = "hs_roster_session" if ROSTER else "hs_session"
CSRF_COOKIE_NAME = "hs_roster_csrf" if ROSTER else "hs_csrf"
SESSION_COOKIE_AGE = 28800
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SAMESITE = "Strict"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
DATA_UPLOAD_MAX_MEMORY_SIZE = 9000000

DATABASES["default"]["TEST"] = {"NAME": DATA / "tests.sqlite3"}

LIVE = os.environ.get("HAISHU_LIVE") == "1"
BACKUP_DIR = Path(os.environ.get("BACKUP_DIR", DATA / "vault"))
if os.environ.get("PGHOST"):
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ["PGHOST"],
        "PORT": os.getenv("PGPORT", "5432"),
        "NAME": os.environ["PGDATABASE"],
        "USER": os.environ["PGUSER"],
        "PASSWORD": os.environ["PGPASSWORD"],
        "OPTIONS": {"connect_timeout": 5},
    }
if LIVE:
    import re

    hostname = os.environ["PUBLIC_HOST"]
    if (
        not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", hostname)
        or DEMO
        or len(SECRET_KEY) < 50
        or not os.environ.get("PGHOST")
        or not os.environ.get("BACKUP_KEY")
    ):
        raise RuntimeError("正式环境参数缺失或配置错误")
    ALLOWED_HOSTS = [hostname]
    CSRF_TRUSTED_ORIGINS = ["https://" + hostname]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 86400
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("HTTPS_SUBDOMAINS") == "1"
    SECURE_REFERRER_POLICY = "same-origin"
    FILE_UPLOAD_TEMP_DIR = str(DATA)
