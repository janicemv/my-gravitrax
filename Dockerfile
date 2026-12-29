FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements-base.txt requirements-prod.txt ./
RUN pip install -r requirements-prod.txt

COPY . .
# Settings need these two, but collecting static files uses neither.
RUN SECRET_KEY=build DATABASE_URL=sqlite://:memory: python manage.py collectstatic --noinput

RUN useradd --system app
USER app
CMD ["./start-prod.sh"]
