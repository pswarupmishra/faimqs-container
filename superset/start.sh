#!/bin/sh
set -eu
superset db upgrade
superset init
exec gunicorn --bind 0.0.0.0:8088 --workers 2 --threads 4 --timeout 180 'superset.app:create_app()'
