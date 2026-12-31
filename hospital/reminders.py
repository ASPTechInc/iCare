# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Reminds patients and doctors of appointments: by email and with calendar files (iCalendar, RFC 5545)."""

import logging
import uuid
from datetime import UTC, timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import APPOINTMENT_LENGTH, Appointment, SiteSettings

logger = logging.getLogger(__name__)


def upcoming(**who):
    """Approved appointments in the next seven days, soonest first."""
    now = timezone.now()
    return Appointment.objects.filter(
        status=True, startsAt__gt=now, startsAt__lte=now + timedelta(days=7), **who
    ).order_by('startsAt')


def send():
    """Email everyone whose appointment is soon, once. Returns the number of emails sent.

    Emails can be read along the way, so they never say what the appointment is about.
    """
    now = timezone.now()
    due = Appointment.objects.filter(
        status=True, remindedAt=None, startsAt__gt=now, startsAt__lte=now + timedelta(hours=settings.REMINDER_HOURS)
    )
    sent = 0
    for appointment in due:
        people = {user.id: user for user in User.objects.filter(id__in=[appointment.patientId, appointment.doctorId])}
        when = timezone.localtime(appointment.startsAt).strftime('%A %d %B %Y at %H:%M (%Z)')
        reached = False
        for person, other in (
            (people.get(appointment.patientId), f'Dr {appointment.doctorName}'),
            (people.get(appointment.doctorId), appointment.patientName),
        ):
            if not person or not person.email:
                continue
            text = f'Hello {person.first_name},\n\nThis is a reminder of your appointment with {other} on {when}.\n'
            try:
                EmailMessage('Appointment reminder', text, to=[person.email]).send()
            except OSError:  # includes every error smtplib raises
                logger.exception('A reminder could not be sent')
            else:
                reached = True
                sent += 1
        # if neither email went out, the next run tries again
        if reached:
            Appointment.objects.filter(pk=appointment.pk).update(remindedAt=now)
    return sent


def calendar_file(appointment, other):
    """The appointment for any calendar application, with alarms a day and an hour before."""

    def escape(text):
        for character in ('\\', ';', ','):
            text = text.replace(character, f'\\{character}')
        return ' '.join(text.split())

    def utc(moment):
        return moment.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')

    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//ASPTechnologies Incorporation//iCare//EN',
        'BEGIN:VEVENT',
        # always the same for one appointment, so adding it again replaces the old entry
        f'UID:{uuid.uuid5(SiteSettings.get().site_id, f"Appointment/{appointment.pk}")}',
        f'DTSTAMP:{utc(timezone.now())}',
        f'DTSTART:{utc(appointment.startsAt)}',
        f'DTEND:{utc(appointment.startsAt + APPOINTMENT_LENGTH)}',
        f'SUMMARY:{escape(f"Appointment with {other}")}',
        'CLASS:PRIVATE',
    ]
    for before in ('-P1D', '-PT1H'):
        lines += [
            'BEGIN:VALARM',
            'ACTION:DISPLAY',
            'DESCRIPTION:Appointment reminder',
            f'TRIGGER:{before}',
            'END:VALARM',
        ]
    lines += ['END:VEVENT', 'END:VCALENDAR']
    return ''.join(f'{fold(line)}\r\n' for line in lines)


def fold(line):
    """Break a line after at most 75 bytes, never inside a letter, as the standard asks."""
    parts, size = [''], 0
    for character in line:
        width = len(character.encode())
        if size + width > 75:
            parts.append('')
            size = 1  # the space that marks a continued line
        parts[-1] += character
        size += width
    return '\r\n '.join(parts)
