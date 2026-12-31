# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django.conf import settings
from django.core.management.base import BaseCommand

from hospital import reminders


class Command(BaseCommand):
    help = 'Emails a reminder for appointments that are soon. Run it regularly, for example every 15 minutes.'

    def handle(self, *args, **options):
        if not settings.EMAIL_HOST_NAME:
            self.stdout.write('No reminders sent: email is not set up. See .env.example.')
            return
        self.stdout.write(f'Reminders sent: {reminders.send()}')
