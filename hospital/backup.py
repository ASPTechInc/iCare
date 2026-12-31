# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Saves everything the website stores in one .backup file and brings it back.

A .backup file is a ZIP archive with:
- manifest.json: the format number, iCare's version, when it was made, the currency and the website's identity
- data.json: accounts, doctors, patients, appointments and invoices, as Django writes them
- media/: profile pictures

It holds health data and (hashed) passwords and is not encrypted, so keep it somewhere safe.
"""

import io
import json
import os
import re
import uuid
import zipfile

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.contrib.sessions.models import Session
from django.core import serializers
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.color import no_style
from django.db import DatabaseError, connection, transaction
from django.db.models import Max
from django.utils import timezone
from PIL import Image

from . import money
from .documents import current_version
from .models import Appointment, Doctor, Patient, PatientDischargeDetails, SiteSettings

FORMAT = 1
# In an order where each model comes after the ones it refers to
MODELS = [Group, User, Doctor, Patient, Appointment, PatientDischargeDetails]
# iCare decides who may do what by group and superuser status, not by Django's single permissions
SKIPPED_FIELDS = {'permissions', 'user_permissions'}
PICTURE = re.compile(r'profile_pic/(Doctor|Patient)ProfilePic/[^/\\]+')
MAX_FILES = 100_000
MAX_BYTES = 2 * 1024**3


class BackupError(Exception):
    """The file cannot be imported. The message is meant for the person importing it."""


def file_name(prefix='icare'):
    return f'{prefix}-{timezone.now():%Y-%m-%d-%H%M%S}.backup'


def create(file):
    """Write a backup to an open binary file."""
    # each model in turn, so that importing can follow the same order
    objects = [item for model in MODELS for item in model.objects.order_by('pk')]
    fields = {field.name for model in MODELS for field in (*model._meta.fields, *model._meta.many_to_many)}
    site = SiteSettings.get()
    manifest = {
        'app': 'iCare',
        'format': FORMAT,
        'version': current_version(),
        'created': timezone.now().isoformat(),
        'currency': site.currency,
        'site_id': str(site.site_id),
    }
    with zipfile.ZipFile(file, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('manifest.json', json.dumps(manifest, indent=2))
        archive.writestr('data.json', serializers.serialize('json', objects, fields=fields - SKIPPED_FIELDS))
        for name in pictures_of(objects):
            if default_storage.exists(name):
                with default_storage.open(name) as picture:
                    archive.writestr(f'media/{name}', picture.read())


def save_copy(prefix):
    """Save a backup in the backups folder, readable only by the user who runs the website."""
    os.makedirs(settings.BACKUP_DIR, mode=0o700, exist_ok=True)
    path = os.path.join(settings.BACKUP_DIR, file_name(prefix))
    with open(path, 'xb', opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
        create(file)
    return path


def pictures_of(objects):
    return [item.profile_pic.name for item in objects if isinstance(item, (Doctor, Patient)) and item.profile_pic]


def read(file):
    """Check a backup completely, before anything is changed. Returns its records, pictures and settings."""
    try:
        with zipfile.ZipFile(file) as archive:
            # look at the sizes before unpacking: a tiny ZIP can hold gigabytes
            entries = archive.infolist()
            if len(entries) > MAX_FILES or sum(entry.file_size for entry in entries) > MAX_BYTES:
                raise BackupError('This backup is too large.')
            manifest = json.loads(archive.read('manifest.json'))
            if manifest['app'] != 'iCare':
                raise BackupError('This is not an iCare backup.')
            if manifest['format'] > FORMAT:
                raise BackupError('This backup was made by a newer version of iCare. Update iCare first.')
            site = {'currency': manifest['currency'], 'site_id': uuid.UUID(manifest['site_id'])}
            if site['currency'] not in money.CURRENCIES:
                raise BackupError('This backup uses a currency iCare does not know.')
            records = list(serializers.deserialize('json', archive.read('data.json').decode()))
            names = set(archive.namelist())
            pictures = {}
            for name in pictures_of([record.object for record in records]):
                # a made-up name must not write outside the pictures folder
                if not PICTURE.fullmatch(name) or '..' in name:
                    raise BackupError('This backup has a picture with an unsafe name.')
                if f'media/{name}' in names:
                    pictures[name] = archive.read(f'media/{name}')
                    Image.open(io.BytesIO(pictures[name])).verify()
    except BackupError:
        raise
    except Exception as error:  # a damaged file can fail in many ways, all with the same meaning
        raise BackupError('This is not an iCare backup or it is damaged.') from error

    if any(type(record.object) not in MODELS for record in records):
        raise BackupError('This backup has records that do not belong in it.')
    if not any(isinstance(r.object, User) and r.object.is_superuser and r.object.is_active for r in records):
        raise BackupError("This backup has no site owner's account, so nobody could manage the website afterwards.")
    return records, pictures, site


def skip_used_numbers():
    """Make the database number new people after everyone the records mention, deleted people included.

    Appointments and invoices stay when a person is deleted. On a new server their number would
    be free again and the next person to get it would see them.
    """
    appointments = Appointment.objects.aggregate(patient=Max('patientId'), doctor=Max('doctorId'))
    doctor = Patient.objects.aggregate(last=Max('assignedDoctorId'))['last']
    last_user = max(filter(None, [*appointments.values(), doctor]), default=0)
    last_patient = PatientDischargeDetails.objects.aggregate(last=Max('patientId'))['last'] or 0

    # A row with the highest number moves the counter, which stays there when the row is gone
    user = User(pk=max(last_user, User.objects.aggregate(last=Max('pk'))['last']) + 1, username=str(uuid.uuid4()))
    user.save(force_insert=True)
    last_patient = max(last_patient, Patient.objects.aggregate(last=Max('pk'))['last'] or 0)
    Patient(pk=last_patient + 1, user=user).save(force_insert=True)
    with connection.cursor() as cursor:
        for sql in connection.ops.sequence_reset_sql(no_style(), MODELS):
            cursor.execute(sql)
    user.delete()


def restore(file):
    """Replace everything with the backup. Returns where the copy of the replaced data was saved."""
    records, pictures, site = read(file)
    SiteSettings.get()  # makes the row if it is missing, for update() below
    copy = save_copy('before-import')
    try:
        with transaction.atomic():
            # backwards, so nothing is deleted while other records still need it
            for model in reversed(MODELS):
                model.objects.all().delete()
            for record in records:
                record.save()
            skip_used_numbers()
            SiteSettings.objects.filter(pk=1).update(**site)
            # user numbers now mean other people, so everyone has to log in again
            Session.objects.all().delete()
    except (DatabaseError, ValueError, OverflowError) as error:
        raise BackupError('The records in this backup do not fit together. Nothing was changed.') from error
    # last, because files cannot be rolled back the way the database can
    for name, content in pictures.items():
        default_storage.delete(name)
        default_storage.save(name, ContentFile(content))
    return copy
