# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Reads settings from the environment and the git-ignored .env file."""

import os
import secrets

from django.core.exceptions import ImproperlyConfigured


def load_env_file(path):
    """Copy NAME=value lines from `path` into the environment. Variables already set there win."""
    try:
        with open(path) as file:
            lines = file.read().splitlines()
    except FileNotFoundError:
        return
    values = {}
    for line in lines:
        name, equals, value = line.partition('=')
        if equals and not name.lstrip().startswith('#'):
            values[name.strip()] = value.strip().strip('"\'')
    for name, value in values.items():
        # Docker Compose passes a variable that is not set as an empty one
        if not os.environ.get(name):
            os.environ[name] = value


def env_bool(name, default):
    value = os.environ.get(name, '').strip().lower()
    return value in ('1', 'true', 'yes', 'on') if value else default


def env_list(name):
    return [item.strip() for item in os.environ.get(name, '').split(',') if item.strip()]


def secret_key(path, create):
    """Return ICARE_SECRET_KEY.

    When it is not set, `create` decides: make a random key and save it in the .env file at
    `path` (development) or stop with an explanation (a live site).
    """
    key = os.environ.get('ICARE_SECRET_KEY', '').strip()
    if key:
        return key
    if not create:
        raise ImproperlyConfigured(f'Set ICARE_SECRET_KEY in the environment or in {path}.')

    key = secrets.token_urlsafe(50)
    # 0o600: when this creates the file, only this user can read it
    with open(path, 'a+', opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
        file.seek(0)
        text = file.read()
        file.write('\n' if text and not text.endswith('\n') else '')
        file.write(f'ICARE_SECRET_KEY={key}\n')
    os.environ['ICARE_SECRET_KEY'] = key
    return key
