#!/bin/bash
set -e
cd /www/wwwroot/47.99.196.56/出入库

if [ ! -d "venv" ]; then
  python3 -m venv venv
fi

source venv/bin/activate
pip install -U pip
pip install -r requirements.txt

export SECRET_KEY="${SECRET_KEY:-please-change-this-secret-key}"
export PORT="${PORT:-5002}"

exec gunicorn -w 2 -b 127.0.0.1:${PORT} --timeout 120 wsgi:app
