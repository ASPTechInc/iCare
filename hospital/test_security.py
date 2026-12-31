# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for who can open what and for keeping people's data apart."""

import json
import os
import subprocess
import sys
from datetime import date
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, SimpleTestCase
from django.urls import get_resolver, reverse

from . import backup, exchange, fhir, hl7v2
from .models import Appointment, Doctor, Patient, PatientDischargeDetails, SiteSettings
from .test_records import RecordTestCase
from .test_settings import SettingsTestCase
from .tests import PASSWORD, in_days, picture

# Addresses that need no login. Everything else must refuse visitors, including pages added later.
PUBLIC = {
    "", "aboutus", "contactus", "settings", "whats-new", "privacy-policy", "free-software",
    "adminclick", "doctorclick", "patientclick", "doctorsignup", "patientsignup",
    "adminlogin", "doctorlogin", "patientlogin", "afterlogin", "logout",
}  # fmt: skip


def discharge(patient, **changes):
    details = {
        "patientId": patient.pk,
        "patientName": "Pat Test",
        "assignedDoctorName": "Dora",
        "address": "2 Low Street",
        "admitDate": date.today(),
        "releaseDate": date.today(),
        "daySpent": 0,
        "roomCharge": 0,
        "medicineCost": 0,
        "doctorFee": 50,
        "OtherCharge": 0,
        "total": 50,
    }
    return PatientDischargeDetails.objects.create(**{**details, **changes})


class PageAccessTests(RecordTestCase):
    def pages(self):
        """Every address of the website except Django's own admin site, with a real record filled in."""
        appointment = self.appointment()
        for pattern in get_resolver().url_patterns:
            route = str(pattern.pattern)
            if route == "admin/":
                continue
            if "(fhir|hl7v2)" in route:
                yield route, "/settings/records/fhir"
                continue
            if "patient" in route:
                number = self.patient.pk
            elif "doctor" in route:
                number = self.doctor.pk
            else:
                number = appointment.pk
            yield route, "/" + route.replace("<int:pk>", str(number)).replace("<path:name>", "none.gif")

    def test_visitors_can_open_only_the_public_pages(self):
        self.client.logout()
        for route, address in self.pages():
            with self.subTest(page=route):
                status = self.client.get(address).status_code
                if route in PUBLIC:
                    self.assertIn(status, (200, 302, 405))
                else:
                    self.assertIn(status, (302, 404, 405))

    def test_pages_of_one_role_are_closed_to_the_others(self):
        owners = {
            "ada": ("admin-", "update-", "discharge-"),
            "dora": ("doctor-", "search"),
            "pat": ("patient-", "searchdoctor"),
        }
        pages = list(self.pages())
        for username in owners:
            self.login(username)
            for route, address in pages:
                for owner, starts in owners.items():
                    if owner != username and route.startswith(starts) and route != "searchdoctor":
                        with self.subTest(user=username, page=route):
                            self.assertEqual(self.client.get(address).status_code, 302)

    def test_changes_by_the_wrong_person_change_nothing(self):
        appointment = self.appointment(status=False)
        for username in ("dora", "pat"):
            self.login(username)
            for name, number in (
                ("delete-doctor-from-hospital", self.doctor.pk),
                ("delete-patient-from-hospital", self.patient.pk),
                ("approve-appointment", appointment.pk),
                ("reject-appointment", appointment.pk),
                ("discharge-patient", self.patient.pk),
            ):
                with self.subTest(user=username, action=name):
                    self.assertEqual(self.client.post(reverse(name, args=[number])).status_code, 302)
        appointment.refresh_from_db()
        self.assertFalse(appointment.status)
        self.assertEqual((Doctor.objects.count(), Patient.objects.count()), (1, 1))
        self.assertFalse(PatientDischargeDetails.objects.exists())

    def test_admins_made_on_the_website_do_not_own_the_server(self):
        self.login("ada")
        self.client.post(
            reverse("adminsignup"),
            {"first_name": "A", "last_name": "B", "username": "second", "password": PASSWORD, "is_superuser": "on"},
        )
        second = User.objects.get(username="second")
        self.assertEqual((second.is_superuser, second.is_staff), (False, False))
        self.login("second")
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 200)
        self.assertRedirects(self.client.get("/admin/"), "/admin/login/?next=/admin/")

    def test_admin_site_lists_every_kind_of_record(self):
        User.objects.create_superuser("root", password=PASSWORD)
        self.login("root")
        self.appointment()
        discharge(self.patient)
        for model in ("doctor", "patient", "appointment", "patientdischargedetails"):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(f"/admin/hospital/{model}/").status_code, 200)

    def test_booking_for_someone_else_is_not_possible(self):
        olga = self.new_patient("olga")
        self.login("pat")
        self.client.post(
            reverse("patient-book-appointment"),
            {
                "description": "x",
                "doctorId": self.doctor.user_id,
                "startsAt": in_days(2),
                "patientId": olga.user_id,
                "status": "on",
            },
        )
        appointment = Appointment.objects.get()
        self.assertEqual((appointment.patientId, appointment.status), (self.patient.user_id, False))


class BrowserProtectionTests(RecordTestCase):
    def test_typed_code_is_shown_as_text(self):
        code = "<script>alert(1)</script>"
        User.objects.filter(username__in=["pat", "dora"]).update(first_name=code)
        Patient.objects.update(symptoms=code, address=code)
        self.appointment(description=code)
        Appointment.objects.update(patientName=code, doctorName=code)
        pages = {
            "ada": ["admin-dashboard", "admin-view-patient", "admin-view-doctor", "admin-view-appointment"],
            "dora": ["doctor-dashboard", "doctor-view-patient", "doctor-view-appointment"],
            "pat": ["patient-dashboard", "patient-view-doctor", "patient-view-appointment", "my-account"],
        }
        for username, names in pages.items():
            self.login(username)
            for name in names:
                with self.subTest(page=name):
                    self.assertNotContains(self.client.get(reverse(name)), code)

    def test_forms_from_other_websites_are_refused(self):
        strict = Client(enforce_csrf_checks=True)
        for address in ("/contactus", "/patientsignup", "/patientlogin"):
            with self.subTest(form=address):
                self.assertEqual(strict.post(address, {}).status_code, 403)

    def test_protective_headers_and_cookies(self):
        response = self.client.get("/")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.client.post("/patientlogin", {"username": "pat", "password": PASSWORD})
        self.assertTrue(self.client.cookies["sessionid"]["httponly"])
        self.assertEqual(self.client.cookies["sessionid"]["samesite"], "Lax")

    def test_login_does_not_lead_to_other_websites(self):
        response = self.client.post(
            "/patientlogin?next=https://evil.example/", {"username": "pat", "password": PASSWORD}
        )
        self.assertRedirects(response, "/afterlogin", target_status_code=302)

    def test_passwords_are_never_stored_as_typed(self):
        self.assertNotIn(PASSWORD, User.objects.get(username="pat").password)

    def test_search_without_a_word_lists_everyone(self):
        self.login("dora")
        self.assertContains(self.client.get(reverse("search")), "2 Low Street")
        self.login("pat")
        self.assertContains(self.client.get(reverse("searchdoctor")), "1 High Street")


class DeletedPeopleTests(SettingsTestCase):
    """Invoices and appointments outlive the person, so nobody else may ever get that person's number."""

    def forget_numbers(self):
        """Act like a new server, whose database has not numbered anyone yet."""
        User.objects.all().delete()
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM sqlite_sequence")
        User.objects.create_superuser("fresh", password=PASSWORD)

    def test_new_people_never_inherit_records_after_an_import(self):
        # the last patient and the last doctor leave; their records stay
        doctor = Doctor.objects.create(user=self.make_user("dan", "DOCTOR"), address="x", mobile="1", status=True)
        last = Patient.objects.create(
            user=self.make_user("olga", "PATIENT"), address="x", mobile="1", symptoms="Secret", status=True
        )
        Patient.objects.filter(pk=self.patient.pk).update(assignedDoctorId=doctor.user_id)
        discharge(last)
        Appointment.objects.create(patientId=last.user_id, doctorId=doctor.user_id, description="Secret", status=True)
        last.user.delete()
        doctor.user.delete()
        path = backup.save_copy("test")
        self.forget_numbers()
        with open(path, "rb") as file:
            backup.restore(file)
        self.assertEqual(User.objects.count(), 4)

        new = Patient.objects.create(
            user=self.make_user("new", "PATIENT"), address="x", mobile="1", symptoms="Flu", status=True
        )
        self.assertGreater(new.pk, last.pk)
        self.assertGreater(new.user_id, last.user_id)
        self.login("new")
        self.assertEqual(self.client.get(reverse("download-pdf", args=[new.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("patient-view-appointment")), "Secret")
        new_doctor = Doctor.objects.create(user=self.make_user("dee", "DOCTOR"), address="x", mobile="1", status=True)
        self.assertGreater(new_doctor.user_id, doctor.user_id)

    def test_admin_can_still_open_the_invoice_of_a_deleted_patient(self):
        discharge(self.patient)
        number = self.patient.pk
        self.patient.user.delete()
        self.login("ada")
        self.assertEqual(self.client.get(reverse("download-pdf", args=[number])).status_code, 200)

    def test_a_failed_invoice_says_so(self):
        discharge(self.patient)
        self.login("ada")
        with mock.patch("hospital.views.pisa.pisaDocument", return_value=mock.Mock(err=1)):
            response = self.client.get(reverse("download-pdf", args=[self.patient.pk]))
        self.assertContains(response, "could not be created", status_code=500)

    def test_backup_works_when_a_picture_file_is_missing(self):
        self.patient.profile_pic = picture()
        self.patient.save()
        self.patient.profile_pic.storage.delete(self.patient.profile_pic.name)
        path = backup.save_copy("test")
        with open(path, "rb") as file:
            records, pictures, _ = backup.read(file)
        self.assertEqual(pictures, {})
        self.assertTrue(records)

    def test_backup_with_an_unknown_currency_is_refused(self):
        SiteSettings.get()
        SiteSettings.objects.update(currency="XXX")
        with open(backup.save_copy("test"), "rb") as file, self.assertRaisesMessage(backup.BackupError, "currency"):
            backup.read(file)


class ExchangeEdgeTests(RecordTestCase):
    def test_appointments_with_unknown_people_are_left_out(self):
        self.appointment(doctor=self.new_doctor("dan"))
        User.objects.get(username="dan").delete()
        kinds = [entry["resource"]["resourceType"] for entry in fhir.bundle()["entry"]]
        self.assertNotIn("Appointment", kinds)
        text = json.dumps(
            {
                "resourceType": "Bundle",
                "entry": [
                    {"fullUrl": "urn:x"},
                    {"resource": {"resourceType": "Patient", "id": "p", "name": [{"family": "A"}]}},
                    {
                        "resource": {
                            "resourceType": "Appointment",
                            "id": "a",
                            "status": "booked",
                            "participant": [{"actor": {"reference": "Patient/p"}}],
                        }
                    },
                ],
            }
        )
        self.assertEqual(exchange.add(exchange.read(text.encode())), (1, 0))

    def test_repeated_messages_about_one_patient(self):
        message = "MSH|^~\\&|||||||ADT^A08|1|P|2.5\rPID|1||5^^^H||A^B\rPV1|1|I|||||7^C^D^^^^^^H\r"
        records = hl7v2.read(message * 2)
        self.assertEqual((len(records.patients), len(records.doctors)), (1, 1))

    def test_patient_without_a_doctor(self):
        Patient.objects.update(assignedDoctorId=None)
        text = hl7v2.write()
        self.assertNotIn("PV1", text)
        self.assertEqual(hl7v2.read(text).patients[0].doctor, "")

    def test_very_large_files_are_refused(self):
        User.objects.create_superuser("root", password=PASSWORD)
        self.login("root")
        file = SimpleUploadedFile("records.json", bytes(50 * 1024 * 1024 + 1))
        response = self.client.post(reverse("import-records"), {"file": file}, follow=True)
        self.assertContains(response, "too large")


class EmailSettingsTests(SimpleTestCase):
    def mailer(self, **environment):
        """The email settings iCare works out from these variables, in a separate Python process."""
        code = "import json; from iCare import settings; print(json.dumps(settings.MAILERS['default']))"
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=settings.BASE_DIR,
            env={**os.environ, "ICARE_SECRET_KEY": "x", "ICARE_EMAIL_HOST": "smtp.example.org", **environment},
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(result.stdout)["OPTIONS"]

    def test_email_is_encrypted_unless_turned_off(self):
        for port, ssl, tls in (("587", False, True), ("465", True, False)):
            with self.subTest(port=port):
                options = self.mailer(ICARE_EMAIL_PORT=port)
                self.assertEqual((options["port"], options["use_ssl"], options["use_tls"]), (int(port), ssl, tls))
        self.assertFalse(self.mailer(ICARE_EMAIL_PORT="25", ICARE_EMAIL_ENCRYPT="False")["use_tls"])
