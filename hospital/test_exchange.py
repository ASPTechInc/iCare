# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for exchanging records in HL7 FHIR R4 and HL7 v2."""

import json
from datetime import UTC, date, datetime, timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from . import exchange, fhir, hl7v2
from .models import Appointment, Doctor, Patient, PatientDischargeDetails, SiteSettings
from .test_records import RecordTestCase
from .tests import PASSWORD

# Written the way other systems do, not the way iCare does
OTHER_FHIR = {
    "resourceType": "Bundle",
    "type": "searchset",
    "entry": [
        {
            "fullUrl": "https://other.example/Patient/p1",
            "resource": {
                "resourceType": "Patient",
                "id": "p1",
                "identifier": [{"system": "https://fhir.nhs.uk/Id/nhs-number", "value": "9000000009"}],
                "name": [{"use": "official", "family": "Núñez", "given": ["María", "José"]}],
                "telecom": [
                    {"system": "email", "value": "m@example.org"},
                    {"system": "phone", "value": "+34 600 000 000"},
                ],
                "address": [{"line": ["1 Calle Mayor"], "city": "Madrid", "postalCode": "28001"}],
                "generalPractitioner": [{"reference": "Practitioner/d1"}],
            },
        },
        {"resource": {"resourceType": "Practitioner", "id": "d1", "name": [{"text": "Ana Ruiz"}]}},
        {
            "resource": {
                "resourceType": "PractitionerRole",
                "practitioner": {"reference": "Practitioner/d1"},
                "specialty": [{"coding": [{"display": "Cardiology"}]}],
            }
        },
        {"resource": {"resourceType": "Condition", "subject": {"reference": "Patient/p1"}, "code": {"text": "Asthma"}}},
        {
            "resource": {
                "resourceType": "Condition",
                "subject": {"reference": "https://other.example/Patient/p1"},
                "code": {"coding": [{"code": "J45", "display": "Hay fever"}]},
            }
        },
        {"resource": {"resourceType": "Observation", "id": "o1", "status": "final"}},
        {
            "resource": {
                "resourceType": "Appointment",
                "id": "a1",
                "status": "booked",
                "start": "2099-06-01T09:00:00+02:00",
                "description": "Review",
                "participant": [
                    {"actor": {"reference": "Location/x"}},
                    {"actor": {"reference": "Patient/p1"}},
                    {"actor": {"reference": "Practitioner/d1"}},
                ],
            }
        },
        {"resource": {"resourceType": "Appointment", "id": "a2", "status": "cancelled", "participant": []}},
    ],
}
OTHER_HL7 = (
    "MSH|^~\\&|LAB|HOSP|||20260101120000||ADT^A04|1|P|2.3\r"
    "PID|1||12345^^^HOSP^MR~999^^^NHS||O'Brien^Se\\T\\n^J||19700101|M|||10 High St^^Leeds^^LS1 1AA||01132 000000|\r"
    "PV1|1|I|||||77^Ruiz^Ana^^^Dr^^^HOSP\r"
    "DG1|1||J45^Asthma^I10\rDG1|2||R05^Cough^I10\r"
    "MSH|^~\\&|LAB|HOSP|||20260101120000||ORU^R01|2|P|2.3\rPID|1||777^^^HOSP||Not^Me\r"
)


class ExchangeTestCase(RecordTestCase):
    def setUp(self):
        super().setUp()
        User.objects.create_superuser("root", password=PASSWORD)
        self.login("root")

    def upload(self, content):
        if not isinstance(content, bytes):
            content = (content if isinstance(content, str) else json.dumps(content)).encode()
        file = SimpleUploadedFile("records", content)
        return self.client.post(reverse("import-records"), {"file": file}, follow=True)

    def fill(self):
        self.booking = self.appointment(
            description="ECG | heart & lungs", startsAt=timezone.now().replace(microsecond=0) + timedelta(days=1)
        )
        self.appointment(status=False)
        User.objects.filter(username="pat").update(first_name="Zofia", last_name="Łuk^asik|&", email="z@example.org")
        PatientDischargeDetails.objects.create(
            patientId=self.patient.pk,
            patientName="Zofia",
            assignedDoctorName="Dora",
            address="x",
            admitDate=date.today(),
            releaseDate=date.today(),
            daySpent=0,
            roomCharge=0,
            medicineCost=0,
            doctorFee="12.5",
            OtherCharge=0,
            total="12.5",
        )

    def forget(self):
        """Act as another website that has none of these people."""
        User.objects.filter(username__in=["pat", "dora"]).delete()
        Appointment.objects.all().delete()
        SiteSettings.objects.update(site_id="00000000-0000-4000-8000-000000000001")


class FhirTests(ExchangeTestCase):
    def test_records_of_another_system(self):
        self.assertContains(self.upload(OTHER_FHIR), "Added 3 records; 0 were already here")
        patient = Patient.objects.get(user__last_name="Núñez")
        self.assertEqual(
            (patient.user.first_name, patient.mobile, patient.address, patient.symptoms, patient.status),
            ("María José", "+34 600 000 000", "1 Calle Mayor, Madrid, 28001", "Asthma, Hay fever", False),
        )
        self.assertFalse(patient.user.has_usable_password())
        doctor = Doctor.objects.get(user_id=patient.assignedDoctorId)
        self.assertEqual((doctor.get_name, doctor.department, doctor.status), ("Ana Ruiz", "Cardiology", False))
        appointment = Appointment.objects.get()
        self.assertEqual((appointment.startsAt, appointment.status), (datetime(2099, 6, 1, 7, tzinfo=UTC), False))
        self.assertEqual((appointment.patientId, appointment.doctorId), (patient.user_id, doctor.user_id))
        self.assertContains(self.upload(OTHER_FHIR), "Added 0 records; 3 were already here")
        # every page that lists them works
        for page in ("admin-approve-patient", "admin-approve-doctor", "admin-approve-appointment", "admin-dashboard"):
            self.assertEqual(self.client.get(reverse(page)).status_code, 200)

    def test_export_and_import_into_another_icare(self):
        self.fill()
        response = self.client.post(reverse("export-records", args=["fhir"]))
        self.assertEqual(response["Content-Type"], "application/fhir+json; charset=utf-8")
        self.assertContains(self.upload(response.content), "Added 0 records; 4 were already here")
        self.forget()
        self.assertContains(self.upload(response.content), "Added 4 records")
        patient = Patient.objects.get()
        self.assertEqual(
            (patient.get_name, patient.symptoms, patient.address), ("Zofia Łuk^asik|&", "Cough", "2 Low Street")
        )
        self.assertEqual(Doctor.objects.get().user_id, patient.assignedDoctorId)
        self.assertEqual({a.startsAt for a in Appointment.objects.all()}, {self.booking.startsAt, None})

    def test_resources_follow_the_rules_of_fhir(self):
        self.fill()
        data = fhir.bundle()
        found = {}
        for entry in data["entry"]:
            found.setdefault(entry["resource"]["resourceType"], []).append(entry["resource"])
        self.assertEqual(
            set(found),
            {"Practitioner", "PractitionerRole", "Patient", "Condition", "Appointment", "Encounter", "Invoice"},
        )
        for appointment in found["Appointment"]:
            # app-2: start and end together; app-3: no time only for proposals
            self.assertEqual("start" in appointment, "end" in appointment)
            self.assertTrue("start" in appointment or appointment["status"] == "proposed")
        self.assertEqual(found["Invoice"][0]["totalGross"], {"value": 12.5, "currency": "GBP"})
        addresses = [entry["fullUrl"] for entry in data["entry"]]
        self.assertEqual(len(addresses), len(set(addresses)))
        text = json.dumps(data)
        self.assertNotIn('""', text)
        self.assertNotIn("[]", text)

    def test_patients_take_only_their_own_record(self):
        self.fill()
        self.new_patient("olga", self.new_doctor("dan"))
        self.login("pat")
        text = self.client.get(reverse("download-my-fhir")).content.decode()
        self.assertIn("Zofia", text)
        self.assertIn("Dora", text)
        for other in ("olga", "Olga", "Dan"):
            self.assertNotIn(other, text)
        self.login("dora")
        self.assertEqual(self.client.get(reverse("download-my-fhir")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("my-account")), "FHIR")


class Hl7v2Tests(ExchangeTestCase):
    def test_messages_of_another_system(self):
        self.assertContains(self.upload(OTHER_HL7), "Added 2 records")
        patient = Patient.objects.get(user__last_name="O'Brien")
        self.assertEqual(
            (patient.user.first_name, patient.address, patient.mobile, patient.symptoms, patient.externalId),
            ("Se&n", "10 High St, Leeds, LS1 1AA", "01132 000000", "Asthma, Cough", "HOSP|12345"),
        )
        self.assertEqual(Doctor.objects.get(user_id=patient.assignedDoctorId).get_name, "Ana Ruiz")
        self.assertFalse(User.objects.filter(last_name="Not").exists())
        self.assertContains(self.upload(OTHER_HL7.replace("\r", "\r\n")), "2 were already here")

    def test_old_encoding(self):
        self.upload(OTHER_HL7.replace("O'Brien", "Müller").encode("latin-1"))
        self.assertTrue(User.objects.filter(last_name="Müller").exists())

    def test_export_and_import_into_another_icare(self):
        self.fill()
        content = self.client.post(reverse("export-records", args=["hl7v2"])).content
        self.assertTrue(content.startswith(b"MSH|^~\\&|iCare|"))
        self.assertContains(self.upload(content), "Added 0 records; 2 were already here")
        self.forget()
        self.assertContains(self.upload(content), "Added 2 records")
        self.assertEqual(Patient.objects.get().get_name, "Zofia Łuk^asik|&")
        self.assertEqual(Patient.objects.get().symptoms, "Cough")

    def test_text_cannot_add_segments(self):
        Patient.objects.update(symptoms="Cough\rPID|1||evil")
        self.assertEqual(len(hl7v2.read(hl7v2.write()).patients), 1)


class ImportSafetyTests(ExchangeTestCase):
    def test_wrong_files_add_nothing(self):
        users = User.objects.count()
        no_zone = json.loads(json.dumps(OTHER_FHIR).replace("+02:00", ""))
        wrong = {
            "empty": "",
            "text": "hello",
            "broken json": "{",
            "other json": "{}",
            "deep": "{" + '"a":{' * 100_000,
            "no people": {"resourceType": "Bundle", "entry": []},
            "wrong shape": {"resourceType": "Patient", "name": "x"},
            "no time zone": no_zone,
            "no number": "MSH|^~\\&|||||||ADT^A28\rPID|1||||A^B",
            "short header": "MSH",
            "long key": {"resourceType": "Patient", "id": "x" * 400, "name": [{"family": "A"}]},
        }
        for name, content in wrong.items():
            with self.subTest(file=name):
                self.assertContains(self.upload(content), "alert-danger")
        self.assertEqual(User.objects.count(), users)
        self.assertContains(self.client.post(reverse("import-records"), follow=True), "Choose an HL7 file")

    def test_long_text_is_cut_and_names_get_free_usernames(self):
        for number in range(2):
            person = {
                "resourceType": "Patient",
                "id": str(number),
                "name": [{"family": "李" * 500, "given": ["Al"]}],
                "address": [{"text": "x" * 999}],
            }
            self.assertContains(self.upload(person), "Added 1 records")
        self.assertEqual(sorted(User.objects.filter(first_name="Al").values_list("username", flat=True)), ["al", "al2"])
        self.assertEqual(max(len(p.address) for p in Patient.objects.all()), 40)

    def test_a_file_cannot_change_or_approve_anyone(self):
        person = {
            "resourceType": "Patient",
            "identifier": [{"system": exchange.own_system(), "value": f"Patient/{self.patient.pk}"}],
            "active": True,
            "name": [{"family": "Changed"}],
        }
        self.assertContains(self.upload(person), "Added 0 records")
        self.patient.user.refresh_from_db()
        self.assertEqual(self.patient.user.last_name, "Test")
        self.upload({"resourceType": "Patient", "id": "n", "active": True, "name": [{"family": "New"}]})
        self.assertFalse(Patient.objects.get(user__last_name="New").status)

    def test_only_the_owner_can_exchange_everyones_records(self):
        for username in (None, "ada", "dora", "pat"):
            self.client.logout()
            if username:
                self.login(username)
            for url in (
                reverse("import-records"),
                reverse("export-records", args=["fhir"]),
                reverse("export-records", args=["hl7v2"]),
            ):
                with self.subTest(user=username, url=url):
                    self.assertRedirects(self.client.post(url), f"/settings?next={url}")
                    self.assertEqual(self.client.get(url).status_code, 405)
