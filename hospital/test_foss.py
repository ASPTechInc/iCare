# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for what keeps iCare free and private: no outside services and people own their data."""

import re
from datetime import date
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.core import mail
from django.test import SimpleTestCase
from django.urls import URLPattern, get_resolver, reverse

from .models import Appointment, Patient, PatientDischargeDetails
from .tests import PASSWORD, HospitalTestCase

# Anything a browser would load by itself; links people click are fine
LOADED = re.compile(
    r"""<(?:script|img|iframe|source)[^>]*?src=["']([^"']+)|<link[^>]*?href=["']([^"']+)|url\(["']?([^"')]+)"""
)


class NoOutsideServicesTests(HospitalTestCase):
    def pages(self):
        """Every page that opens without arguments, for each kind of visitor."""
        skip = {"logout", "download-my-data", "searchdoctor", "search"}
        paths = {
            str(p.pattern): p.name
            for p in get_resolver().url_patterns
            if isinstance(p, URLPattern) and "<" not in str(p.pattern) and p.name not in skip
        }
        for username in (None, "ada", "dora", "pat"):
            self.client.logout()
            if username:
                self.login(username)
            for path in paths:
                response = self.client.get(f"/{path}")
                if response.status_code == 200:
                    yield username, path, response

    def test_pages_load_only_files_of_this_website(self):
        seen = 0
        for username, path, response in self.pages():
            seen += 1
            with self.subTest(user=username, page=path):
                for found in LOADED.findall(response.content.decode()):
                    address = next(filter(None, found))
                    if address.startswith("data:"):
                        continue
                    self.assertTrue(address.startswith("/static/"), address)
                    self.assertIsNotNone(finders.find(address.removeprefix("/static/")), f"{address} is missing")
        self.assertGreater(seen, 40)

    def test_browsers_are_told_to_refuse_other_websites(self):
        policy = self.client.get("/").headers["Content-Security-Policy"]
        self.assertIn("default-src 'self'", policy)
        self.assertNotIn("http", policy)

    def test_vendored_styles_load_nothing_from_elsewhere(self):
        for name in ("bootstrap/bootstrap.min.css", "fontawesome/css/all.min.css", "fontawesome/css/v4-shims.min.css"):
            with self.subTest(file=name), open(finders.find(f"vendor/{name}")) as file:
                self.assertNotRegex(file.read(), r"url\([\"']?(https?:)?//")

    def test_only_the_source_reports_and_the_developer_are_links_to_other_websites(self):
        allowed = {settings.SOURCE_URL, settings.REPORT_URL, settings.DEVELOPER_URL}
        found = set()
        for username, path, response in self.pages():
            if path.startswith("admin/"):  # Django's own admin site
                continue
            links = set(re.findall(r"""<a[^>]*?href=["'](https?:[^"']+|//[^"']+)""", response.content.decode()))
            found |= links
            with self.subTest(user=username, page=path):
                self.assertLessEqual(links, allowed)
        self.assertEqual(found, allowed)

    def test_every_layout_links_to_the_settings_page(self):
        for username, page in (
            (None, "/"),
            ("ada", "/admin-doctor"),
            ("dora", "/doctor-patient"),
            ("pat", "/patient-appointment"),
        ):
            with self.subTest(user=username):
                if username:
                    self.login(username)
                self.assertContains(self.client.get(page), 'href="/settings"')

    def test_a_changed_copy_can_point_to_its_own_source(self):
        with self.settings(SOURCE_URL="https://example.org/my-icare"):
            for page in ("free-software", "settings"):
                self.assertContains(self.client.get(reverse(page)), 'href="https://example.org/my-icare"')


class MyDataTests(HospitalTestCase):
    def test_needs_a_login(self):
        for name in ("my-account", "download-my-data", "change-password"):
            with self.subTest(page=name):
                self.assertRedirects(self.client.get(reverse(name)), f"/patientlogin?next={reverse(name)}")

    def test_patient_gets_everything_stored_about_them_and_nobody_else(self):
        other = Patient.objects.create(
            user=self.make_user("olga", "PATIENT"), address="Secret Road", mobile="1", symptoms="Flu"
        )
        Appointment.objects.create(
            patientId=self.patient.user_id, doctorName="Dora", description="Check-up", status=True
        )
        Appointment.objects.create(patientId=other.user_id, doctorName="Dora", description="Private matter")
        for patient, total in ((self.patient, 50), (other, 999)):
            PatientDischargeDetails.objects.create(
                patientId=patient.pk,
                patientName=patient.get_name,
                assignedDoctorName="Dora",
                address=patient.address,
                admitDate=date.today(),
                releaseDate=date.today(),
                daySpent=0,
                roomCharge=0,
                medicineCost=0,
                doctorFee=total,
                OtherCharge=0,
                total=total,
            )
        self.login("pat")
        response = self.client.get(reverse("download-my-data"))
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "no-store")
        data = response.json()
        self.assertEqual(data["account"]["username"], "pat")
        self.assertEqual(data["patient"]["symptoms"], "Cough")
        self.assertEqual(data["patient"]["assigned_doctor"], "Dora Test")
        self.assertEqual([a["description"] for a in data["appointments"]], ["Check-up"])
        self.assertEqual([i["total"] for i in data["invoices"]], ["50.00"])
        for private in ("Secret Road", "Private matter", "999", "password", User.objects.get(username="pat").password):
            self.assertNotIn(private, response.content.decode())

    def test_doctor_gets_their_own_details_but_no_patients(self):
        Appointment.objects.create(patientId=self.patient.user_id, doctorId=self.doctor.user_id, description="Check-up")
        self.login("dora")
        data = self.client.get(reverse("download-my-data")).json()
        self.assertEqual(data["doctor"]["address"], "1 High Street")
        self.assertEqual(set(data), {"account", "doctor"})

    def test_people_waiting_for_approval_can_get_their_data_too(self):
        Patient.objects.update(status=False)
        self.login("pat")
        self.assertContains(self.client.get("/afterlogin"), reverse("my-account"))
        self.assertTemplateUsed(self.client.get(reverse("my-account")), "hospital/homebase.html")
        self.assertFalse(self.client.get(reverse("download-my-data")).json()["patient"]["approved"])

    def test_change_password(self):
        self.login("pat")
        url = reverse("change-password")
        new = "another-long-password"
        wrong = self.client.post(url, {"old_password": "wrong", "new_password1": new, "new_password2": new})
        self.assertContains(wrong, "alert-danger")
        right = self.client.post(
            url, {"old_password": PASSWORD, "new_password1": new, "new_password2": new}, follow=True
        )
        self.assertContains(right, "Your password has been changed.")
        self.assertTrue(self.client.login(username="pat", password=new))


class ContactFormTests(SimpleTestCase):
    message = {"Name": "Sam", "Email": "sam@example.com", "Message": "Hello"}

    def test_goes_to_the_hospital_and_replies_go_to_the_visitor(self):
        with self.settings(CONTACT_EMAIL="desk@example.org"):
            self.client.post("/contactus", self.message)
        self.assertEqual(mail.outbox[0].to, ["desk@example.org"])
        self.assertEqual(mail.outbox[0].reply_to, ["sam@example.com"])

    def test_line_breaks_in_the_name_cannot_add_headers(self):
        self.client.post("/contactus", {**self.message, "Name": "Sam\nBcc: a@b.c"})
        self.assertNotIn("\n", mail.outbox[0].subject)

    def test_visitor_is_told_when_sending_fails(self):
        with (
            mock.patch("hospital.views.EmailMessage.send", side_effect=ConnectionRefusedError),
            self.assertLogs("hospital.views"),
        ):
            response = self.client.post("/contactus", self.message)
        self.assertContains(response, "could not be sent")
