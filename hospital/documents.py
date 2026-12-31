# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Shows the project's own documents inside the website, so readers need not leave it."""

import os
import re
from functools import lru_cache

import markdown
from django.conf import settings
from django.utils.safestring import mark_safe


def read(name):
    try:
        with open(os.path.join(settings.BASE_DIR, name), encoding='utf-8') as file:
            return file.read()
    except FileNotFoundError:
        return ''


def to_html(text):
    """Turn Markdown from this project's files (never from users) into HTML without links."""
    html = markdown.markdown(
        text, extensions=['tables', 'fenced_code', 'sane_lists', 'toc'], extension_configs={'toc': {'baselevel': 2}}
    )
    return mark_safe(re.sub(r'</?a\b[^>]*>', '', html))


@lru_cache
def changelog():
    """Every version in CHANGELOG.md, newest first. A version starts at a heading like `# [v1.0.0](...)`."""
    parts = re.split(r'^# \[(v[^\]]+)\].*$', read('CHANGELOG.md'), flags=re.MULTILINE)
    return [{'version': version, 'html': to_html(text)} for version, text in zip(parts[1::2], parts[2::2], strict=True)]


def current_version():
    versions = changelog()
    return versions[0]['version'] if versions else 'v0.0.0'
