# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""HL7 version 2 patient messages (ADT), which most older hospital systems use.

Writes one ADT^A28 message ("add person") per patient, in version 2.5.1. Reads the ADT messages that
describe a patient, in any 2.x version. Appointments and invoices are exchanged with FHIR only.
"""

import re

from django.utils import timezone

from . import exchange
from .models import Doctor, Patient

# Messages with a patient's current details: admit, register, pre-admit, update and add person
READABLE = {'A01', 'A04', 'A05', 'A08', 'A28', 'A31'}
ESCAPES = {'F': '|', 'S': '^', 'T': '&', 'R': '~', 'E': '\\'}


def escape(text):
    """Text that cannot be mistaken for HL7's own separators or start a new line."""
    text = ' '.join(str(text or '').split())
    return re.sub(r'[|^&~\\]', lambda found: next(f'\\{n}\\' for n, c in ESCAPES.items() if c == found[0]), text)


def write():
    now = timezone.localtime().strftime('%Y%m%d%H%M%S%z')
    doctors = {doctor.user_id: doctor for doctor in Doctor.objects.select_related('user')}
    messages = []
    for patient in Patient.objects.select_related('user').order_by('pk'):

        def number(item):
            system, _, value = exchange.key_of(item).partition('|')
            return escape(value), escape(system)

        value, system = number(patient)
        lines = [
            f'MSH|^~\\&|iCare||||{now}||ADT^A28^ADT_A05|{patient.pk}-{now}|P|2.5.1|||||||UNICODE UTF-8',
            f'EVN||{now}',
            f'PID|1||{value}^^^&{system}&URI^PI||{escape(patient.user.last_name)}^{escape(patient.user.first_name)}'
            f'||||||{escape(patient.address)}||{escape(patient.mobile)}',
        ]
        doctor = doctors.get(patient.assignedDoctorId)
        if doctor:
            value, system = number(doctor)
            name = f'{escape(doctor.user.last_name)}^{escape(doctor.user.first_name)}'
            lines.append(f'PV1|1|N|||||{value}^{name}^^^^^^&{system}&URI')
        lines.append(f'DG1|1||^{escape(patient.symptoms)}|||W')
        messages.append('\r'.join(lines) + '\r')
    return ''.join(messages)


def read(text):
    # every message starts with an MSH line; anything before the first one is ignored
    messages, current = [], None
    for line in filter(None, re.split(r'[\r\n]+', text)):
        if line.startswith('MSH'):
            current = []
            messages.append(current)
        if current is not None:
            current.append(line)
    records, seen = exchange.Records(), set()
    for lines in messages:
        read_message(lines, records, seen)
    return records


def read_message(lines, records, seen):
    # each message says which separators it uses, right after "MSH"
    header = lines[0]
    field, (component, repeat, escaper, part) = header[3], header[4:8]

    def text(value):
        pattern = rf'{re.escape(escaper)}([FSTRE]){re.escape(escaper)}'
        return re.sub(pattern, lambda found: ESCAPES[found[1]], value).strip()

    segments = {}
    for line in lines:
        name, *fields = line.split(field)
        segments.setdefault(name, []).append([name, *fields])

    def get(segment, position):
        """The components of a field's first repetition."""
        fields = segments.get(segment, [[]])[0]
        return (fields[position] if position < len(fields) else '').split(repeat)[0].split(component)

    def at(values, position):
        return values[position] if position < len(values) else ''

    def key(number, authority):
        # an authority is a name or a unique identifier in its second part
        parts = authority.split(part)
        return f'{text(at(parts, 1)) or text(parts[0]) or "hl7"}|{text(number)}'

    # MSH counts the separator itself as its first field
    kind = get('MSH', 8)
    if kind[0] != 'ADT' or at(kind, 1) not in READABLE:
        return
    identity, name = get('PID', 3), get('PID', 5)
    if not identity[0]:
        raise ValueError('a patient without a number')

    doctor_key = ''
    attending = get('PV1', 7)
    if attending[0]:
        doctor_key = key(attending[0], at(attending, 8))
        if doctor_key not in seen:
            seen.add(doctor_key)
            records.doctors.append(exchange.Person(doctor_key, text(at(attending, 2)), text(at(attending, 1))))
    patient_key = key(identity[0], at(identity, 3))
    if patient_key in seen:
        return
    seen.add(patient_key)
    diagnoses = []
    for fields in segments.get('DG1', []):
        coded = at(fields, 3).split(component)
        diagnoses.append(text(at(coded, 1)) or text(at(fields, 4)) or text(coded[0]))
    phone = get('PID', 13)
    records.patients.append(
        exchange.Person(
            patient_key,
            text(at(name, 1)),
            text(name[0]),
            ', '.join(filter(None, (text(item.replace(part, ' ')) for item in get('PID', 11)[:6]))),
            text(phone[0]) or text(at(phone, 11)) or text(at(phone, 6)),
            symptoms=', '.join(filter(None, diagnoses)),
            doctor=doctor_key,
        )
    )
