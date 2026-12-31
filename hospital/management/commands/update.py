# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from hospital.models import SiteSettings


class Command(BaseCommand):
    help = 'Installs the newest iCare release, if there is one.'

    def add_arguments(self, parser):
        parser.add_argument('--check', action='store_true', help='only say whether there is a new release')
        parser.add_argument(
            '--auto',
            action='store_true',
            help='do nothing unless automatic updates are on and never fail; for starting or scheduling',
        )

    def handle(self, *args, check, auto, **options):
        if not settings.SELF_UPDATE:
            if auto:
                return
            raise CommandError('This copy of iCare was built without updates.')
        if auto and not SiteSettings.get().auto_update:
            return
        from hospital import updates

        try:
            version = updates.newer_release()
            if not version:
                message = 'iCare is up to date.'
            elif check:
                message = f'{version} is available.'
            else:
                updates.install(version)
                message = f'Updated to {version}. If the website still shows the old version, restart it.'
        except updates.UpdateError as error:
            message = f'Update failed: {error}'
            SiteSettings.note_update(message)
            if not auto:
                raise CommandError(message) from error
            self.stderr.write(message)
            return
        SiteSettings.note_update(message)
        self.stdout.write(message)
