# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django.core.management.base import BaseCommand, CommandError

from hospital import backup


class Command(BaseCommand):
    help = 'Replaces all data and pictures with those in a .backup file.'

    def add_arguments(self, parser):
        parser.add_argument('file')

    def handle(self, *args, file, **options):
        try:
            with open(file, 'rb') as opened:
                copy = backup.restore(opened)
        except (OSError, backup.BackupError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f'Imported. The replaced data is saved in {copy}')
