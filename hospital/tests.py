# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for the main journeys of admins, doctors and patients."""

import base64
import io
import os
import shutil
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from iCare.env import env_bool, env_list, load_env_file, secret_key

from .models import Appointment, Doctor, Patient, PatientDischargeDetails

PASSWORD = "a-long-test-password"
# A 1x1 pixel GIF, for profile picture uploads
PIXEL = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


def in_days(days, hour=10, minute=0):
    """A time as the browser's date and time box sends it."""
    day = timezone.localtime() + timedelta(days=days)
    return day.replace(hour=hour, minute=minute).strftime("%Y-%m-%dT%H:%M")


def picture():
    return SimpleUploadedFile("face.gif", PIXEL, content_type="image/gif")


# Real password hashing is slow on purpose; tests do not need it
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class HospitalTestCase(TestCase):
    """One admin, one approved doctor and one approved patient of that doctor."""

    def setUp(self):
        # Uploads go to a throwaway folder, never into the project's static folder
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)

        self.admin = self.make_user("ada", "ADMIN")
        self.doctor = Doctor.objects.create(
            user=self.make_user("dora", "DOCTOR"), address="1 High Street", mobile="0100", status=True
        )
        self.patient = Patient.objects.create(
            user=self.make_user("pat", "PATIENT"),
            address="2 Low Street",
            mobile="0200",
            symptoms="Cough",
            assignedDoctorId=self.doctor.user_id,
            status=True,
        )

    def make_user(self, username, group):
        user = User.objects.create_user(username, password=PASSWORD, first_name=username.title(), last_name="Test")
        user.groups.add(Group.objects.get_or_create(name=group)[0])
        return user

    def login(self, username):
        self.assertTrue(self.client.login(username=username, password=PASSWORD))

    def assert_pages_load(self, names):
        for name in names:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class PublicPageTests(HospitalTestCase):
    def test_public_pages_load(self):
        for path in (
            "/",
            "/aboutus",
            "/contactus",
            "/adminclick",
            "/doctorclick",
            "/patientclick",
            "/doctorsignup",
            "/patientsignup",
            "/adminlogin",
            "/doctorlogin",
            "/patientlogin",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_contact_form_sends_an_email(self):
        response = self.client.post("/contactus", {"Name": "Sam", "Email": "sam@example.com", "Message": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Sam || sam@example.com")

    def test_dashboards_need_a_login(self):
        for role in ("admin", "doctor", "patient"):
            with self.subTest(role=role):
                response = self.client.get(reverse(f"{role}-dashboard"))
                self.assertRedirects(response, f"/{role}login?next=/{role}-dashboard")


class AccountTests(HospitalTestCase):
    def sign_up(self, role, **extra):
        data = {"first_name": "New", "last_name": "Person", "username": "newbie", "password": PASSWORD, **extra}
        return self.client.post(f"/{role}signup", data)

    def test_only_an_admin_can_add_an_admin(self):
        for username in (None, "dora", "pat"):
            with self.subTest(user=username):
                self.client.logout()
                if username:
                    self.login(username)
                self.assertRedirects(self.sign_up("admin"), "/adminlogin?next=/adminsignup")
                self.assertFalse(User.objects.filter(username="newbie").exists())

        self.login("ada")
        self.assertRedirects(self.sign_up("admin"), reverse("admin-dashboard"))
        self.client.logout()
        response = self.client.post("/adminlogin", {"username": "newbie", "password": PASSWORD}, follow=True)
        self.assertTemplateUsed(response, "hospital/admin_dashboard.html")

    def test_superuser_is_the_first_admin(self):
        User.objects.create_superuser("root", password=PASSWORD)
        response = self.client.post("/adminlogin", {"username": "root", "password": PASSWORD}, follow=True)
        self.assertTemplateUsed(response, "hospital/admin_dashboard.html")

    def test_doctor_waits_until_an_admin_approves(self):
        self.sign_up("doctor", address="3 New Road", mobile="0300", department="Cardiologist", profile_pic=picture())
        doctor = Doctor.objects.get(user__username="newbie")
        self.assertFalse(doctor.status)

        self.login("newbie")
        self.assertTemplateUsed(self.client.get("/afterlogin"), "hospital/doctor_wait_for_approval.html")

        self.login("ada")
        self.client.post(reverse("approve-doctor", args=[doctor.pk]))
        self.login("newbie")
        self.assertRedirects(self.client.get("/afterlogin"), reverse("doctor-dashboard"))

    def test_patient_waits_until_an_admin_approves(self):
        self.sign_up(
            "patient",
            address="4 New Road",
            mobile="0400",
            symptoms="Fever",
            assignedDoctorId=self.doctor.user_id,
            profile_pic=picture(),
        )
        patient = Patient.objects.get(user__username="newbie")
        self.assertFalse(patient.status)

        self.login("newbie")
        self.assertTemplateUsed(self.client.get("/afterlogin"), "hospital/patient_wait_for_approval.html")

        self.login("ada")
        self.client.post(reverse("approve-patient", args=[patient.pk]))
        self.login("newbie")
        self.assertRedirects(self.client.get("/afterlogin"), reverse("patient-dashboard"))

    def test_nobody_can_approve_themselves_at_sign_up(self):
        self.sign_up("doctor", address="x", mobile="1", department="Cardiologist", status="on")
        self.assertFalse(Doctor.objects.get(user__username="newbie").status)
        User.objects.get(username="newbie").delete()

        self.sign_up(
            "patient", address="x", mobile="1", symptoms="Flu", assignedDoctorId=self.doctor.user_id, status="on"
        )
        self.assertFalse(Patient.objects.get(user__username="newbie").status)

    def test_unapproved_users_cannot_open_pages_by_address(self):
        Doctor.objects.update(status=False)
        Patient.objects.update(status=False)
        pages = {
            "dora": ["doctor-dashboard", "doctor-view-patient", "doctor-view-appointment"],
            "pat": ["patient-dashboard", "patient-book-appointment", "patient-view-doctor", "searchdoctor"],
        }
        for username, names in pages.items():
            self.login(username)
            for name in names:
                with self.subTest(page=name):
                    response = self.client.get(reverse(name), {"query": "x"}, follow=True)
                    self.assertContains(response, "/logout")
                    self.assertEqual(response.request["PATH_INFO"], "/afterlogin")

    def test_admin_added_doctors_are_approved(self):
        self.login("ada")
        self.client.post(
            reverse("admin-add-doctor"),
            {
                "first_name": "New",
                "last_name": "Doctor",
                "username": "newbie",
                "password": PASSWORD,
                "address": "x",
                "mobile": "1",
                "department": "Cardiologist",
            },
        )
        self.assertTrue(Doctor.objects.get(user__username="newbie").status)

    def test_after_login_page_without_a_login_or_role(self):
        self.assertRedirects(self.client.get("/afterlogin"), "/")
        User.objects.create_user("nobody", password=PASSWORD)
        self.login("nobody")
        self.assertRedirects(self.client.get("/afterlogin"), reverse("my-account"))

    def test_logout_button_logs_out(self):
        self.login("ada")
        self.assertContains(self.client.get(reverse("admin-dashboard")), '<form method="post" action="/logout">')
        self.assertEqual(self.client.post("/logout").status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_pictures_are_shown_only_to_the_people_who_may_see_them(self):
        self.new_picture(self.doctor)
        self.new_picture(self.patient)
        olga = Patient.objects.create(
            user=self.make_user("olga", "PATIENT"), address="x", mobile="1", symptoms="x", status=True
        )
        dan = Doctor.objects.create(user=self.make_user("dan", "DOCTOR"), address="x", mobile="1", status=True)
        Doctor.objects.create(user=self.make_user("wait", "DOCTOR"), address="x", mobile="1")
        may_see = {
            self.doctor: {"ada": 200, "dora": 200, "pat": 200, "olga": 200, "dan": 200, "wait": 404, None: 404},
            self.patient: {"ada": 200, "dora": 200, "pat": 200, "olga": 404, "dan": 404, "wait": 404, None: 404},
        }
        for person, expected in may_see.items():
            for username, status in expected.items():
                with self.subTest(picture=str(person), user=username):
                    self.client.logout()
                    if username:
                        self.login(username)
                    response = self.client.get(person.picture_url)
                    self.assertEqual(response.status_code, status)
                    if status == 200:
                        self.assertEqual(b"".join(response.streaming_content), PIXEL)
                        self.assertIn("private", response["Cache-Control"])

        # an approved appointment lets another doctor see the patient's picture
        Appointment.objects.create(patientId=self.patient.user_id, doctorId=dan.user_id, status=True)
        self.login("dan")
        self.assertEqual(self.client.get(self.patient.picture_url).status_code, 200)
        self.assertEqual(olga.picture_url, "/static/images/patient.svg")

    def new_picture(self, person):
        person.profile_pic = picture()
        person.save()

    def test_picture_addresses_open_nothing_else(self):
        self.login("ada")
        for name in ("db.sqlite3", "../db.sqlite3", "%2e%2e/.env", "profile_pic/none.gif"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(f"/media/{name}").status_code, 404)

    def test_picture_is_deleted_with_the_person(self):
        self.new_picture(self.patient)
        storage, name = self.patient.profile_pic.storage, self.patient.profile_pic.name
        self.assertTrue(storage.exists(name))
        with self.captureOnCommitCallbacks(execute=True):
            self.patient.user.delete()
        self.assertFalse(storage.exists(name))


class AdminTests(HospitalTestCase):
    def setUp(self):
        super().setUp()
        self.login("ada")

    def test_admin_pages_load(self):
        self.assert_pages_load(
            [
                "admin-dashboard",
                "admin-doctor",
                "admin-view-doctor",
                "admin-add-doctor",
                "admin-approve-doctor",
                "admin-view-doctor-specialisation",
                "admin-patient",
                "admin-view-patient",
                "admin-add-patient",
                "admin-approve-patient",
                "admin-discharge-patient",
                "admin-appointment",
                "admin-view-appointment",
                "admin-add-appointment",
                "admin-approve-appointment",
            ]
        )

    def test_update_pages_load(self):
        for name, pk in (("update-doctor", self.doctor.pk), ("update-patient", self.patient.pk)):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name, args=[pk])).status_code, 200)

    def test_delete_doctor_also_deletes_the_account(self):
        self.client.post(reverse("delete-doctor-from-hospital", args=[self.doctor.pk]))
        self.assertFalse(User.objects.filter(username="dora").exists())

    def test_discharge_totals_the_bill_and_makes_a_pdf(self):
        # admitDate is auto_now, so update() is the only way to set it
        Patient.objects.filter(pk=self.patient.pk).update(admitDate=date.today() - timedelta(days=3))
        response = self.client.post(
            reverse("discharge-patient", args=[self.patient.pk]),
            {"roomCharge": 100, "doctorFee": 50, "medicineCost": 20, "OtherCharge": 5},
        )
        self.assertEqual(response.status_code, 200)

        bill = PatientDischargeDetails.objects.get(patientId=self.patient.pk)
        self.assertEqual((bill.daySpent, bill.roomCharge, bill.total), (3, 300, 375))

        pdf = self.client.get(reverse("download-pdf", args=[self.patient.pk]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        text = PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text()
        self.assertIn("Pat Test", text)
        self.assertIn("375", text)


class InvoiceAccessTests(HospitalTestCase):
    def setUp(self):
        super().setUp()
        PatientDischargeDetails.objects.create(
            patientId=self.patient.pk,
            patientName="Pat Test",
            assignedDoctorName="Dora",
            address="2 Low Street",
            admitDate=date.today(),
            releaseDate=date.today(),
            daySpent=0,
            roomCharge=0,
            medicineCost=0,
            doctorFee=50,
            OtherCharge=0,
            total=50,
        )
        self.url = reverse("download-pdf", args=[self.patient.pk])

    def test_logged_out_visitor_is_sent_to_login(self):
        self.assertRedirects(self.client.get(self.url), f"/patientlogin?next={self.url}")

    def test_patient_can_download_their_own_invoice(self):
        self.login("pat")
        self.assertEqual(self.client.get(self.url)["Content-Type"], "application/pdf")

    def test_other_patients_and_doctors_cannot(self):
        Patient.objects.create(
            user=self.make_user("olga", "PATIENT"), address="x", mobile="1", symptoms="Flu", status=True
        )
        for username in ("olga", "dora"):
            with self.subTest(user=username):
                self.login(username)
                self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_missing_invoice_is_not_found(self):
        self.login("ada")
        self.assertEqual(self.client.get(reverse("download-pdf", args=[9999])).status_code, 404)


class DoctorTests(HospitalTestCase):
    def setUp(self):
        super().setUp()
        self.appointment = Appointment.objects.create(
            patientId=self.patient.user_id,
            doctorId=self.doctor.user_id,
            patientName="Pat",
            doctorName="Dora",
            description="Check-up",
            status=True,
        )
        self.login("dora")

    def test_doctor_pages_load(self):
        self.assert_pages_load(
            [
                "doctor-dashboard",
                "doctor-patient",
                "doctor-view-patient",
                "doctor-view-discharge-patient",
                "doctor-appointment",
                "doctor-view-appointment",
                "doctor-delete-appointment",
            ]
        )

    def test_search_finds_own_patients_by_symptom(self):
        self.assertContains(self.client.get(reverse("search"), {"query": "cough"}), "2 Low Street")
        self.assertNotContains(self.client.get(reverse("search"), {"query": "fever"}), "2 Low Street")

    def test_delete_appointment(self):
        self.client.post(reverse("delete-appointment", args=[self.appointment.pk]))
        self.assertFalse(Appointment.objects.exists())

    def test_doctor_cannot_open_the_admin_dashboard(self):
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 302)


class PatientTests(HospitalTestCase):
    def setUp(self):
        super().setUp()
        self.login("pat")

    def test_patient_pages_load(self):
        self.assert_pages_load(
            [
                "patient-dashboard",
                "patient-appointment",
                "patient-book-appointment",
                "patient-view-appointment",
                "patient-view-doctor",
                "patient-discharge",
            ]
        )

    def test_booked_appointment_waits_for_approval(self):
        self.client.post(
            reverse("patient-book-appointment"),
            {"description": "Check-up", "doctorId": self.doctor.user_id, "startsAt": in_days(2)},
        )
        appointment = Appointment.objects.get()
        self.assertFalse(appointment.status)
        self.assertEqual(appointment.patientId, self.patient.user_id)

        self.login("ada")
        self.client.post(reverse("approve-appointment", args=[appointment.pk]))
        appointment.refresh_from_db()
        self.assertTrue(appointment.status)

    def test_search_finds_doctors_by_department(self):
        self.assertContains(self.client.get(reverse("searchdoctor"), {"query": "cardio"}), "1 High Street")


class EnvironmentTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = os.path.join(folder, ".env")
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        self.forget()

    def forget(self):
        for name in ("ICARE_SECRET_KEY", "ICARE_DEBUG", "ICARE_ALLOWED_HOSTS"):
            os.environ.pop(name, None)

    def write(self, text):
        with open(self.path, "w") as file:
            file.write(text)

    def test_key_is_created_once_and_then_reused(self):
        self.write("ICARE_DEBUG=True")  # no newline at the end
        key = secret_key(self.path, create=True)
        self.assertGreaterEqual(len(key), 50)
        self.forget()
        load_env_file(self.path)
        self.assertEqual(secret_key(self.path, create=False), key)
        self.assertTrue(env_bool("ICARE_DEBUG", default=False))

    def test_environment_wins_over_the_file_unless_empty(self):
        self.write("ICARE_SECRET_KEY=from-file\n")
        os.environ["ICARE_SECRET_KEY"] = "from-environment"
        load_env_file(self.path)
        self.assertEqual(secret_key(self.path, create=False), "from-environment")
        os.environ["ICARE_SECRET_KEY"] = ""
        load_env_file(self.path)
        self.assertEqual(secret_key(self.path, create=False), "from-file")

    def test_live_site_refuses_to_start_without_a_key(self):
        with self.assertRaises(ImproperlyConfigured):
            secret_key(self.path, create=False)
        self.assertFalse(os.path.exists(self.path))

    def test_debug_and_hosts(self):
        self.write("# comment\nICARE_DEBUG=False\nICARE_ALLOWED_HOSTS=a.example, b.example\n")
        load_env_file(self.path)
        self.assertFalse(env_bool("ICARE_DEBUG", default=True))
        self.assertEqual(env_list("ICARE_ALLOWED_HOSTS"), ["a.example", "b.example"])
