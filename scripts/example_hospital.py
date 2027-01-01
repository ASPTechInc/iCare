# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Runs iCare with a made-up hospital, for scripts/screenshots.mjs.

Everything is kept in the folder given as the argument: the real database and
pictures are never opened. It is always 31 December 2026 here, so the pictures
look the same every time. Prints one line of JSON when the website is ready and
stops when its input is closed.
"""

import json
import os
import subprocess
import sys
import threading
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

FOLDER = Path(sys.argv[1])
NOW = datetime(2026, 12, 31, 13, tzinfo=UTC)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ['DJANGO_SETTINGS_MODULE'] = 'iCare.settings'
os.environ['ICARE_DEBUG'] = 'True'
os.environ['ICARE_EMAIL_HOST'] = ''

from django.conf import settings  # noqa: E402

settings.DATABASES['default']['NAME'] = str(FOLDER / 'example.sqlite3')
settings.MEDIA_ROOT = str(FOLDER / 'media')
settings.ALLOWED_HOSTS = ['127.0.0.1', 'testserver']
# The accounts are for nobody, so their passwords do not need the slow, safe way
settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Group, User  # noqa: E402
from django.contrib.staticfiles.handlers import StaticFilesHandler  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402
from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402

from hospital import models, views  # noqa: E402


class ExampleDate(date):
    @classmethod
    def today(cls):
        return cls(NOW.year, NOW.month, NOW.day)


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def add_user(name, group):
    first, last = name.split()
    user = User.objects.create_user(first.lower(), password='example', first_name=first, last_name=last)
    user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


def add_doctor(name, number, address, department, approved=True):
    return models.Doctor.objects.create(
        user=add_user(name, 'DOCTOR'),
        mobile=f'01632 96000{number}',
        address=address,
        department=department,
        status=approved,
    )


def add_patient(name, number, address, symptoms, doctor, approved=True):
    patient = models.Patient.objects.create(
        user=add_user(name, 'PATIENT'),
        mobile=f'01632 96001{number}',
        address=address,
        symptoms=symptoms,
        assignedDoctorId=doctor.user_id,
        status=approved,
    )
    # the model always fills in today, so this has to be changed afterwards
    models.Patient.objects.filter(pk=patient.pk).update(admitDate=date(2026, 12, 28))
    return patient


def add_appointment(doctor, patient, day, hour, description, approved=True):
    models.Appointment.objects.create(
        doctorId=doctor.user_id,
        patientId=patient.user_id,
        doctorName=doctor.user.first_name,
        patientName=patient.user.first_name,
        startsAt=datetime(2027, 1, day, hour, tzinfo=UTC),
        description=description,
        status=approved,
    )


def discharge(patient, doctor):
    models.PatientDischargeDetails.objects.create(
        patientId=patient.pk,
        patientName=patient.get_name,
        assignedDoctorName=doctor.user.first_name,
        address=patient.address,
        mobile=patient.mobile,
        symptoms=patient.symptoms,
        admitDate=date(2026, 12, 28),
        releaseDate=date(2026, 12, 31),
        daySpent=3,
        roomCharge=Decimal(300),
        doctorFee=Decimal(250),
        medicineCost=Decimal(60),
        OtherCharge=Decimal(15),
        total=Decimal(625),
    )


def session_of(user):
    client = Client()
    client.force_login(user)
    return client.cookies[settings.SESSION_COOKIE_NAME].value


def main():
    timezone.now = lambda: NOW
    views.date = ExampleDate
    call_command('migrate', verbosity=0)

    # The owner of the website, who sees every setting
    admin = User.objects.create_superuser('alex', password='example', first_name='Alex', last_name='Morgan')
    amara = add_doctor('Amara Okafor', 1, '12 Elm Street', 'Cardiologist')
    jonas = add_doctor('Jonas Weber', 2, '3 Hill Road', 'Dermatologists')
    add_doctor('Mei Tanaka', 3, '27 River Lane', 'Anaesthesiologists')
    add_doctor('Luca Moretti', 4, '8 Park Avenue', 'Allergists/Immunologists', approved=False)

    sofia = add_patient('Sofia Silva', 1, '5 Garden Close', 'Chest pain', amara)
    noah = add_patient('Noah Brown', 2, '41 Station Road', 'Palpitations', amara)
    zofia = add_patient('Zofia Łukasik', 3, '9 Mill Street', 'Skin rash', jonas)
    omar = add_patient('Omar Haddad', 4, '16 Oak Drive', 'Fatigue', amara)
    add_patient('Emma Clark', 5, '2 Bridge Street', 'Headache', amara, approved=False)

    add_appointment(amara, sofia, 1, 9, 'ECG check-up')
    add_appointment(amara, noah, 3, 10, 'Blood pressure review')
    add_appointment(jonas, zofia, 5, 11, 'Allergy test')
    add_appointment(amara, omar, 7, 12, 'Follow-up visit')
    add_appointment(jonas, sofia, 9, 13, 'Mole check', approved=False)
    discharge(sofia, amara)
    discharge(omar, amara)

    # The invoice is a PDF file, which a headless browser does not show
    client = Client()
    client.force_login(sofia.user)
    pdf = FOLDER / 'invoice.pdf'
    pdf.write_bytes(client.get(f'/download-pdf/{sofia.pk}').content)
    subprocess.run(['pdftoppm', '-r', '110', '-png', '-singlefile', pdf, FOLDER / 'invoice'], check=True)

    server = ThreadedWSGIServer(('127.0.0.1', 0), QuietHandler)
    server.set_app(StaticFilesHandler(get_wsgi_application()))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ready = {
        'port': server.server_port,
        'cookie': settings.SESSION_COOKIE_NAME,
        'sessions': {
            'admin': session_of(admin),
            'doctor': session_of(amara.user),
            'patient': session_of(sofia.user),
        },
        'invoice': str(FOLDER / 'invoice.png'),
    }
    print(json.dumps(ready), flush=True)
    sys.stdin.read()


if __name__ == '__main__':
    main()
