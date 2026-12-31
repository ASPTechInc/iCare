# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

# Runs iCare for development. Start it with: docker compose up
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Git is for iCare's own updates
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

RUN useradd --uid 1000 --create-home icare && install -d -o icare -g icare /app
WORKDIR /app

COPY requirement.txt .
RUN pip install --no-cache-dir -r requirement.txt

COPY --chown=icare:icare . .
USER icare

EXPOSE 8000
# "update --auto" does nothing unless the site owner turned on automatic updates in the settings
CMD ["sh", "-c", "python manage.py migrate && python manage.py update --auto; exec python manage.py runserver ${ICARE_BIND:-0.0.0.0:8000}"]
