import os, threading, logging, time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
from django.core.wsgi import get_wsgi_application

app = get_wsgi_application()
from core.operations import cycle, ServiceState
from django.conf import settings
from django.db import transaction, close_old_connections
from waitress import serve


def worker():
    while True:
        try:
            cycle()
        except Exception:
            logging.exception("后台任务失败")
            try:
                ServiceState.objects.update_or_create(
                    pk=1, defaults={"error": "定时任务或备份失败，请检查服务日志"}
                )
            except Exception:
                logging.exception("心跳写入失败")
        finally:
            close_old_connections()
        time.sleep(30)


if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    serve(
        app,
        host="0.0.0.0" if settings.LIVE else "127.0.0.1",
        **(
            {
                "trusted_proxy": os.environ["PROXY_IP"],
                "trusted_proxy_headers": {"x-forwarded-proto", "x-forwarded-for"},
            }
            if settings.LIVE
            else {}
        ),
        port=int(os.getenv("PORT", "8876")),
        threads=6,
        max_request_body_size=8100000,
    )
