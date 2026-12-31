# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Checks GitHub for a new iCare release and installs it with Git.

Nothing here runs unless the site owner asks for it or turns on automatic updates. For application stores and
Linux distributions, which update programs themselves, leave this out: set ICARE_SELF_UPDATE=False or
delete this file. Then the website has no update section, addresses or requests to GitHub.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from django.conf import settings

from . import backup
from .documents import current_version

VERSION = re.compile(r'v(\d+)\.(\d+)\.(\d+)')


class UpdateError(Exception):
    """The update cannot go on. The message is meant for the site owner."""


def numbers(version):
    """v1.10.0 as (1, 10, 0), because as text it would come before v1.9.0."""
    match = VERSION.fullmatch(version)
    if not match:
        raise UpdateError(f'"{version}" is not a version number iCare understands.')
    return tuple(map(int, match.groups()))


def newer_release():
    """The version of the newest release, such as v1.2.0 (None if this copy is up to date)."""
    request = urllib.request.Request(
        settings.UPDATE_CHECK_URL, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'iCare'}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            latest = json.load(response)['tag_name']
    except urllib.error.HTTPError as error:
        if error.code == 404:  # nothing has been released yet
            return None
        raise UpdateError(f'GitHub answered with error {error.code}. Try again later.') from error
    except (OSError, ValueError, KeyError) as error:
        raise UpdateError('Could not reach GitHub. Check the internet connection and try again.') from error
    return latest if numbers(latest) > numbers(current_version()) else None


def run(*command, explain):
    try:
        done = subprocess.run(
            command,
            cwd=settings.BASE_DIR,
            capture_output=True,
            text=True,
            timeout=600,
            # fail instead of waiting for a password nobody can type
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise UpdateError(explain) from error
    if done.returncode:
        raise UpdateError(f'{explain} {done.stderr.strip()[-300:]}')
    return done.stdout


def install(version):
    """Move this copy of iCare to a release. Never overwrites changes made to iCare's own files."""
    numbers(version)  # refuses anything that is not a plain version number
    # Git lists changed files here; an empty answer means there are none
    if run(
        'git',
        'status',
        '--porcelain',
        '--untracked-files=no',
        explain='This copy was not installed with Git, so it cannot update itself.',
    ):
        raise UpdateError("iCare's own files were changed on this server. Save or undo the changes, then update.")
    run('git', 'fetch', '--no-tags', settings.UPDATE_GIT_URL, f'refs/tags/{version}', explain='The download failed.')
    # from here on use the exact commit, in case the tag moves meanwhile
    commit = run('git', 'rev-parse', 'FETCH_HEAD^{commit}', explain='The download failed.').strip()
    run(
        'git',
        'merge-base',
        '--is-ancestor',
        'HEAD',
        commit,
        explain='This copy has local commits, so it cannot update itself. Merge the release with Git instead.',
    )

    backup.save_copy('before-update')
    # Packages first: if they fail, the working version stays in place
    packages = run('git', 'show', f'{commit}:requirement.txt', explain='The release has no list of packages.')
    with open(os.path.join(settings.BASE_DIR, 'requirement.txt'), encoding='utf-8') as file:
        changed = file.read() != packages
    if changed:
        with tempfile.NamedTemporaryFile('w', suffix='.txt') as file:
            file.write(packages)
            file.flush()
            run(
                sys.executable,
                '-m',
                'pip',
                'install',
                '--quiet',
                '-r',
                file.name,
                explain='The new packages could not be installed. Nothing else was changed.',
            )
    run('git', 'merge', '--ff-only', commit, explain='The new version could not be put in place.')
    run(
        sys.executable,
        'manage.py',
        'migrate',
        '--noinput',
        explain='iCare was updated, but the database was not. Run "python manage.py migrate".',
    )


def start_in_background():
    """Update in a separate process, because the website restarts when its files change."""
    subprocess.Popen(
        [sys.executable, 'manage.py', 'update'],
        cwd=settings.BASE_DIR,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
