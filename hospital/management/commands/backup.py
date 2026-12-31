# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django.core.management.base import BaseCommand

from hospital import backup


class Command(BaseCommand):
    help = 'Saves all data and pictures as a .backup file in the backups folder.'

    def handle(self, *args, **options):
        self.stdout.write(f"Saved {backup.save_copy('icare')}")
