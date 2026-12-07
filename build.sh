#!/usr/bin/env bash
# Build step for Render (or any Linux host): Python deps, React build, static files.
set -o errexit

pip install -r backend/requirements.txt

cd frontend
npm ci
npm run build
cd ..

cd backend
python manage.py collectstatic --noinput
