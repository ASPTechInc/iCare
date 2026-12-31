# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for changing records: who may do it, how and what happens with wrong input."""

import io
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from pypdf import PdfReader

from .models import Appointment, Doctor, Patient, PatientDischargeDetails
from .tests import PASSWORD, HospitalTestCase, in_days, picture


class RecordTestCase(HospitalTestCase):
    def appointment(self, patient=None, doctor=None, **extra):
        patient, doctor = patient or self.patient, doctor or self.doctor
        fields = {"description": "Check-up", "status": True, **extra}
        return Appointment.objects.create(
            patientId=patient.user_id,
            doctorId=doctor.user_id,
            patientName=patient.user.first_name,
            doctorName=doctor.user.first_name,
            **fields,
        )

    def new_doctor(self, username, **extra):
        user = self.make_user(username, "DOCTOR")
        return Doctor.objects.create(user=user, address="x", mobile="1", status=True, **extra)

    def new_patient(self, username, doctor=None, **extra):
        fields = {"address": f"{username} street", "mobile": "1", "symptoms": "Flu", "status": True, **extra}
        return Patient.objects.create(
            user=self.make_user(username, "PATIENT"),
            assignedDoctorId=(doctor or self.doctor).user_id,
            **fields,
        )

    def person(self, **extra):
        return {
            "first_name": "New",
            "last_name": "Person",
            "username": "newbie",
            "password": PASSWORD,
            "address": "9 Road",
            "mobile": "0900",
            **extra,
        }


class SafeActionTests(RecordTestCase):
    """Pages that change something need a form (POST) sent from this website."""

    def actions(self):
        appointment = self.appointment()
        for name, pk in (
            ("approve-doctor", self.doctor.pk),
            ("reject-doctor", self.doctor.pk),
            ("delete-doctor-from-hospital", self.doctor.pk),
            ("approve-patient", self.patient.pk),
            ("reject-patient", self.patient.pk),
            ("delete-patient-from-hospital", self.patient.pk),
            ("approve-appointment", appointment.pk),
            ("reject-appointment", appointment.pk),
        ):
            yield name, reverse(name, args=[pk])

    def test_links_and_forged_forms_are_refused(self):
        strict = Client(enforce_csrf_checks=True)
        strict.login(username="ada", password=PASSWORD)
        for name, url in self.actions():
            with self.subTest(action=name):
                self.assertEqual(strict.get(url).status_code, 405)
                self.assertEqual(strict.post(url).status_code, 403)
        self.assertEqual((Doctor.objects.count(), Patient.objects.count(), Appointment.objects.count()), (1, 1, 1))

    def test_only_admins_can_use_them(self):
        for username in (None, "dora", "pat"):
            self.client.logout()
            if username:
                self.login(username)
            for name, url in self.actions():
                with self.subTest(user=username, action=name):
                    self.assertEqual(self.client.post(url).status_code, 302)
            self.assertTrue(Doctor.objects.exists() and Patient.objects.exists())
            self.assertTrue(Appointment.objects.exists())

    def test_missing_records_are_not_found(self):
        self.login("ada")
        for name, _ in self.actions():
            with self.subTest(action=name):
                self.assertEqual(self.client.post(reverse(name, args=[9999])).status_code, 404)
        for name in ("update-doctor", "update-patient", "discharge-patient"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name, args=[9999])).status_code, 404)

    def test_reject_and_delete(self):
        self.login("ada")
        appointment = self.appointment(status=False)
        self.assertContains(self.client.get(reverse("admin-approve-appointment")), "data-confirm")
        self.client.post(reverse("reject-appointment", args=[appointment.pk]))
        self.client.post(reverse("reject-doctor", args=[self.new_doctor("dan").pk]))
        self.client.post(reverse("reject-patient", args=[self.new_patient("paul").pk]))
        self.client.post(reverse("delete-patient-from-hospital", args=[self.patient.pk]))
        self.assertFalse(Appointment.objects.exists())
        self.assertFalse(User.objects.filter(username__in=["dan", "paul", "pat"]).exists())


class AdminFormTests(RecordTestCase):
    def setUp(self):
        super().setUp()
        self.login("ada")

    def test_add_patient(self):
        self.client.post(
            reverse("admin-add-patient"),
            self.person(symptoms="Fever", assignedDoctorId=self.doctor.user_id, profile_pic=picture()),
        )
        patient = Patient.objects.get(user__username="newbie")
        self.assertTrue(patient.status)
        self.assertEqual(patient.assignedDoctorId, self.doctor.user_id)
        self.assertTrue(self.client.login(username="newbie", password=PASSWORD))

    def test_wrong_input_shows_what_is_wrong_and_saves_nothing(self):
        users = User.objects.count()
        taken = self.person(
            username="dora", department="Cardiologist", symptoms="x", assignedDoctorId=self.doctor.user_id
        )
        no_mobile = {**taken, "username": "newbie", "mobile": ""}
        for data in (taken, no_mobile):
            for path in ("/doctorsignup", "/patientsignup", "/admin-add-doctor", "/admin-add-patient"):
                with self.subTest(page=path, username=data["username"], mobile=data["mobile"]):
                    self.assertContains(self.client.post(path, data), "alert-danger")
        self.assertEqual(User.objects.count(), users)

    def test_easy_passwords_are_refused(self):
        for password in ("12345678", "short", "password"):
            for path in ("/doctorsignup", "/patientsignup", "/adminsignup"):
                with self.subTest(page=path, password=password):
                    page = self.client.post(path, self.person(password=password, department="Cardiologist"))
                    self.assertContains(page, "alert-danger")
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_update_doctor_keeps_or_changes_the_password(self):
        url = reverse("update-doctor", args=[self.doctor.pk])
        self.assertContains(self.client.get(url), 'value="1 High Street"')
        data = {
            "first_name": "Dorothy",
            "last_name": "T",
            "username": "dora",
            "address": "New",
            "mobile": "5",
            "department": "Dermatologists",
        }
        self.assertRedirects(self.client.post(url, data), reverse("admin-view-doctor"))
        self.doctor.refresh_from_db()
        self.assertEqual((self.doctor.user.first_name, self.doctor.address), ("Dorothy", "New"))
        self.assertTrue(self.doctor.user.check_password(PASSWORD))

        self.client.post(url, {**data, "new_password": "changed-password"})
        self.doctor.user.refresh_from_db()
        self.assertTrue(self.doctor.user.check_password("changed-password"))
        self.assertContains(self.client.post(url, {**data, "username": "pat"}), "alert-danger")

    def test_update_patient_keeps_the_admission_date(self):
        admitted = date.today() - timedelta(days=5)
        Patient.objects.update(admitDate=admitted)
        other = self.new_doctor("dan")
        url = reverse("update-patient", args=[self.patient.pk])
        self.assertContains(self.client.get(url), f'<option value="{self.doctor.user_id}" selected>')
        self.client.post(
            url,
            {
                "first_name": "Pat",
                "last_name": "T",
                "username": "pat",
                "address": "New",
                "mobile": "5",
                "symptoms": "Cold",
                "assignedDoctorId": other.user_id,
            },
        )
        self.patient.refresh_from_db()
        self.assertEqual((self.patient.symptoms, self.patient.assignedDoctorId), ("Cold", other.user_id))
        self.assertEqual(self.patient.admitDate, admitted)

    def test_days_are_counted_from_approval(self):
        waiting = self.new_patient("paul", status=False)
        Patient.objects.filter(pk=waiting.pk).update(admitDate=date.today() - timedelta(days=9))
        self.client.post(reverse("approve-patient", args=[waiting.pk]))
        waiting.refresh_from_db()
        self.assertEqual((waiting.status, waiting.admitDate), (True, date.today()))

    def test_add_appointment(self):
        url = reverse("admin-add-appointment")
        self.assertContains(self.client.post(url, {"description": "x"}), "alert-danger")
        self.client.post(
            url,
            {
                "description": "Scan",
                "doctorId": self.doctor.user_id,
                "patientId": self.patient.user_id,
                "startsAt": in_days(1),
            },
        )
        appointment = Appointment.objects.get()
        self.assertEqual((appointment.doctorName, appointment.patientName, appointment.status), ("Dora", "Pat", True))

    def test_discharge_refuses_wrong_charges(self):
        url = reverse("discharge-patient", args=[self.patient.pk])
        for wrong in ("", "abc", "-5"):
            with self.subTest(charge=wrong):
                response = self.client.post(
                    url, {"roomCharge": wrong, "doctorFee": 1, "medicineCost": 1, "OtherCharge": 1}
                )
                self.assertContains(response, "alert-danger")
        self.assertFalse(PatientDischargeDetails.objects.exists())

    def test_discharge_works_after_the_doctor_left_and_with_any_alphabet(self):
        self.client.post(reverse("delete-doctor-from-hospital", args=[self.doctor.pk]))
        self.patient.user.first_name = "Łukasz Жанна"
        self.patient.user.save()
        self.client.post(
            reverse("discharge-patient", args=[self.patient.pk]),
            {"roomCharge": 1, "doctorFee": 1, "medicineCost": 1, "OtherCharge": 1},
        )
        pdf = self.client.get(reverse("download-pdf", args=[self.patient.pk]))
        self.assertIn("Łukasz Жанна", PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text())

    def test_admin_is_sent_from_public_pages_to_their_dashboard(self):
        for path in ("/", "/adminclick", "/doctorclick", "/patientclick"):
            with self.subTest(page=path):
                self.assertRedirects(self.client.get(path), "/afterlogin", target_status_code=302)

    def test_longer_lists_need_no_extra_database_queries(self):
        urls = [reverse(name) for name in ("admin-view-doctor", "admin-view-patient", "admin-dashboard")]

        def queries(url):
            with CaptureQueriesContext(connection) as captured:
                self.client.get(url)
            return len(captured)

        before = [queries(url) for url in urls]
        for i in range(3):
            self.new_patient(f"p{i}", self.new_doctor(f"d{i}"))
        self.assertEqual([queries(url) for url in urls], before)


class DoctorPrivacyTests(RecordTestCase):
    def test_doctor_cannot_delete_another_doctors_appointment(self):
        appointment = self.appointment(doctor=self.new_doctor("dan"))
        self.login("dora")
        self.assertEqual(self.client.post(reverse("delete-appointment", args=[appointment.pk])).status_code, 404)
        self.assertTrue(Appointment.objects.exists())

    def test_each_appointment_shows_its_own_patient(self):
        paul = self.new_patient("paul")
        for patient in (self.patient, paul, self.patient):
            self.appointment(patient)
        self.login("dora")
        for name in ("doctor-dashboard", "doctor-view-appointment", "doctor-delete-appointment"):
            with self.subTest(page=name):
                pairs = list(self.client.get(reverse(name)).context["appointments"])
                self.assertEqual(len(pairs), 3)
                for appointment, patient in pairs:
                    self.assertEqual(appointment.patientId, patient.user_id)

    def test_doctors_with_the_same_first_name_see_only_their_own_discharged_patients(self):
        namesake = self.new_doctor("dora2")
        User.objects.filter(pk=namesake.user_id).update(first_name="Dora")
        PatientDischargeDetails.objects.create(
            patientId=self.patient.pk,
            patientName="Pat Test",
            assignedDoctorName="Dora",
            address="x",
            admitDate=date.today(),
            releaseDate=date.today(),
            daySpent=0,
            roomCharge=0,
            medicineCost=0,
            doctorFee=1,
            OtherCharge=0,
            total=1,
        )
        for username, count in (("dora", 1), ("dora2", 0)):
            with self.subTest(doctor=username):
                self.login(username)
                self.assertEqual(self.client.get(reverse("doctor-dashboard")).context["patientdischarged"], count)
                response = self.client.get(reverse("doctor-view-discharge-patient"))
                self.assertEqual(len(response.context["dischargedpatients"]), count)


class PatientPageTests(RecordTestCase):
    def test_dashboard_opens_after_the_doctor_left(self):
        self.doctor.user.delete()
        self.login("pat")
        self.assertContains(self.client.get(reverse("patient-dashboard")), "Not assigned")

    def test_booking_without_a_doctor_shows_what_is_wrong(self):
        self.login("pat")
        self.assertContains(self.client.post(reverse("patient-book-appointment"), {"description": "x"}), "alert-danger")
        self.assertFalse(Appointment.objects.exists())

    def test_discharge_page_shows_the_bill(self):
        self.login("ada")
        self.client.post(
            reverse("discharge-patient", args=[self.patient.pk]),
            {"roomCharge": 1, "doctorFee": 700, "medicineCost": 20, "OtherCharge": 3},
        )
        self.login("pat")
        self.assertContains(self.client.get(reverse("patient-discharge")), "723")
