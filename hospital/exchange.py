# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Exchanges records with other health systems, in open formats: HL7 FHIR R4 and HL7 v2.

`fhir.py` and `hl7v2.py` read files into the simple records below; `add` stores them. Each record keeps
the identifier its original system gave it, so importing the same file again adds nothing twice.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

from django.contrib.auth.models import Group, User
from django.db import transaction

from .models import Appointment, Doctor, Patient, SiteSettings


class ExchangeError(Exception):
    """The file cannot be read. The message is meant for the person importing it."""


@dataclass
class Person:
    key: str
    first: str = ''
    last: str = ''
    address: str = ''
    mobile: str = ''
    department: str = ''  # doctors
    symptoms: str = ''  # patients
    doctor: str = ''  # patients: the key of their doctor


@dataclass
class Booking:
    key: str
    patient: str
    doctor: str
    description: str = ''
    starts: datetime | None = None


@dataclass
class Records:
    doctors: list[Person] = field(default_factory=list)
    patients: list[Person] = field(default_factory=list)
    bookings: list[Booking] = field(default_factory=list)


def own_system():
    """Identifies this website in files, so that it recognises its records."""
    return f'urn:uuid:{SiteSettings.get().site_id}'


def key_of(item):
    """The identifier of a record: the one it came with or this website's own."""
    return item.externalId or f'{own_system()}|{type(item).__name__}/{item.pk}'


def find(model, key):
    system, _, value = key.partition('|')
    if system == own_system():
        kind, _, number = value.partition('/')
        return model.objects.filter(pk=number).first() if kind == model.__name__ and number.isdecimal() else None
    return model.objects.filter(externalId=key).first()


def clip(model, name, text):
    """One line of text, cut to what the field can hold."""
    return ' '.join(str(text).replace('\0', '').split())[: model._meta.get_field(name).max_length]


def new_user(person, group):
    """An account nobody can log in to until an admin sets a password."""
    plain = unicodedata.normalize('NFKD', f'{person.first}.{person.last}').encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9.]', '', plain).strip('.')[:100] or 'imported'
    # ana.ruiz, then ana.ruiz2, ana.ruiz3 and so on
    username, number = base, 1
    while User.objects.filter(username=username).exists():
        number += 1
        username = f'{base}{number}'
    user = User(
        username=username,
        first_name=clip(User, 'first_name', person.first),
        last_name=clip(User, 'last_name', person.last),
    )
    user.set_unusable_password()
    user.save()
    user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


@transaction.atomic
def add(records):
    """Store records that are not here yet. An admin has to approve every one. Returns (added, already here)."""
    added = known = 0
    doctors, patients = {}, {}
    for person in records.doctors:
        doctor = find(Doctor, person.key)
        if doctor:
            known += 1
        else:
            doctor = Doctor.objects.create(
                user=new_user(person, 'DOCTOR'),
                address=clip(Doctor, 'address', person.address),
                mobile=clip(Doctor, 'mobile', person.mobile),
                department=clip(Doctor, 'department', person.department) or 'Not given',
                externalId=person.key,
            )
            added += 1
        doctors[person.key] = doctor
    # doctors came first, so that patients can point to theirs
    for person in records.patients:
        patient = find(Patient, person.key)
        if patient:
            known += 1
        else:
            doctor = doctors.get(person.doctor)
            patient = Patient.objects.create(
                user=new_user(person, 'PATIENT'),
                address=clip(Patient, 'address', person.address),
                mobile=clip(Patient, 'mobile', person.mobile),
                symptoms=clip(Patient, 'symptoms', person.symptoms) or 'Not given',
                assignedDoctorId=doctor.user_id if doctor else None,
                externalId=person.key,
            )
            added += 1
        patients[person.key] = patient
    for booking in records.bookings:
        patient, doctor = patients.get(booking.patient), doctors.get(booking.doctor)
        # an appointment with someone the file does not describe cannot be stored
        if not patient or not doctor:
            continue
        if find(Appointment, booking.key):
            known += 1
            continue
        Appointment.objects.create(
            patientId=patient.user_id,
            doctorId=doctor.user_id,
            patientName=patient.user.first_name[:40],
            doctorName=doctor.user.first_name[:40],
            description=clip(Appointment, 'description', booking.description),
            startsAt=booking.starts,
            externalId=booking.key,
        )
        added += 1
    return added, known


def read(content):
    """Read a file in either format."""
    from . import fhir, hl7v2

    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = content.decode('latin-1')  # older HL7 v2 systems
    text = text.strip()
    try:
        if text.startswith('{'):
            records = fhir.read(text)
        elif text[:3] in ('MSH', 'FHS', 'BHS'):
            records = hl7v2.read(text)
        else:
            raise ExchangeError('This is not an HL7 FHIR (JSON) or HL7 v2 file.')
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError) as error:
        raise ExchangeError('This file is damaged or does not follow the HL7 standard.') from error
    if not records.patients and not records.doctors:
        raise ExchangeError('This file has no patients or doctors that iCare can read.')
    if any(len(item.key) > 300 for item in (*records.doctors, *records.patients, *records.bookings)):
        raise ExchangeError('This file has an identifier that is too long.')
    return records
