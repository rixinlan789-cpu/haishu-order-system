set -eu
umask 077
python manage.py preflight
python manage.py migrate --noinput
python manage.py initlocal
exec python server.py
