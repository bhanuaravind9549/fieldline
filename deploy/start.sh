#!/bin/sh
set -e

cd /app/api
uvicorn fieldline.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

i=0
until python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" 2>/dev/null; do
  i=$((i + 1))
  if [ "$i" -gt 150 ] || ! kill -0 "$API_PID" 2>/dev/null; then
    echo "Fieldline API failed to start" >&2
    exit 1
  fi
  sleep 2
done

cd /app/web
HOSTNAME=0.0.0.0 exec node server.js
