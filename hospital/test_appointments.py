# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for appointment times, reminders and invoice currencies."""

import io
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import money, reminders
from .models import Appointment, PatientDischargeDetails, SiteSettings
from .test_records import RecordTestCase
from .tests import PASSWORD, in_days


class TimeTests(RecordTestCase):
    def book(self, **data):
        self.login("pat")
        data = {"description": "Check-up", "doctorId": self.doctor.user_id, "startsAt": in_days(2), **data}
        return self.client.post(reverse("patient-book-appointment"), data)

    def test_time_is_required_and_in_the_future(self):
        for wrong in ("", "soon", in_days(-1)):
            with self.subTest(time=wrong):
                self.assertContains(self.book(startsAt=wrong), "alert-danger")
        self.assertFalse(Appointment.objects.exists())

    def test_time_is_shown_as_it_was_typed(self):
        self.book(startsAt="2099-07-01T14:30")  # summer time
        self.assertContains(self.client.get(reverse("patient-view-appointment")), "1 Jul 2099, 14:30")
        self.assertEqual(Appointment.objects.get().startsAt.utctimetuple()[3], 13)

    def test_doctor_cannot_have_two_appointments_at_once(self):
        starts = timezone.make_aware(datetime.fromisoformat(in_days(2)))
        self.appointment(startsAt=starts)
        for minutes, free in ((-29, False), (0, False), (29, False), (30, True), (-30, True)):
            with self.subTest(minutes=minutes):
                when = timezone.localtime(starts + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")
                page = self.book(startsAt=when)
                self.assertEqual(page.status_code, 302 if free else 200)
        self.assertEqual(self.book(doctorId=self.new_doctor("dan").user_id).status_code, 302)

    def test_requests_for_the_same_time_cannot_both_be_approved(self):
        starts = timezone.now() + timedelta(days=1)
        first, second = (self.appointment(startsAt=starts, status=False) for _ in range(2))
        self.login("ada")
        self.client.post(reverse("approve-appointment", args=[first.pk]))
        page = self.client.post(reverse("approve-appointment", args=[second.pk]), follow=True)
        self.assertContains(page, "Change the time first")
        self.assertEqual(list(Appointment.objects.filter(status=True)), [first])

    def test_admin_changes_the_time(self):
        appointment = self.appointment(startsAt=timezone.now() + timedelta(days=1), remindedAt=timezone.now())
        url = reverse("update-appointment", args=[appointment.pk])
        self.login("pat")
        self.assertEqual(self.client.post(url, {"startsAt": in_days(3)}).status_code, 302)
        self.login("ada")
        self.assertContains(self.client.get(url), 'type="datetime-local"')
        self.assertContains(self.client.post(url, {"startsAt": in_days(-3)}), "alert-danger")
        self.assertRedirects(self.client.post(url, {"startsAt": in_days(3)}), reverse("admin-view-appointment"))
        appointment.refresh_from_db()
        self.assertEqual(timezone.localtime(appointment.startsAt).strftime("%Y-%m-%dT%H:%M"), in_days(3))
        self.assertIsNone(appointment.remindedAt)

    def test_old_appointments_without_a_time_still_show(self):
        self.appointment()
        for username, page in (
            ("ada", "admin-view-appointment"),
            ("dora", "doctor-view-appointment"),
            ("pat", "patient-view-appointment"),
        ):
            with self.subTest(user=username):
                self.login(username)
                self.assertContains(self.client.get(reverse(page)), "Not set")

    def test_soonest_appointment_comes_first(self):
        now = timezone.now()
        for description, starts in (
            ("none", None),
            ("later", now + timedelta(days=5)),
            ("sooner", now + timedelta(days=1)),
        ):
            self.appointment(description=description, startsAt=starts)
        self.login("dora")
        pairs = self.client.get(reverse("doctor-view-appointment")).context["appointments"]
        self.assertEqual([a.description for a, _ in pairs], ["sooner", "later", "none"])


@override_settings(EMAIL_HOST_NAME="smtp.example.org")
class ReminderTests(RecordTestCase):
    def setUp(self):
        super().setUp()
        User.objects.filter(username="pat").update(email="pat@example.org")
        self.soon = self.appointment(description="Private matter", startsAt=timezone.now() + timedelta(hours=5))

    def send(self):
        output = io.StringIO()
        call_command("send_reminders", stdout=output)
        return output.getvalue()

    def test_one_email_that_does_not_say_what_it_is_about(self):
        self.assertIn("sent: 1", self.send())
        self.assertIn("sent: 0", self.send())
        message = mail.outbox[0]
        self.assertEqual(message.to, ["pat@example.org"])
        self.assertIn("Dr Dora", message.body)
        self.assertIn(timezone.localtime(self.soon.startsAt).strftime("%H:%M"), message.body)
        self.assertNotIn("Private", message.subject + message.body)

    def test_doctor_gets_one_too(self):
        User.objects.filter(username="dora").update(email="dora@example.org")
        self.send()
        self.assertEqual([m.to for m in mail.outbox], [["pat@example.org"], ["dora@example.org"]])

    def test_no_email_for_other_appointments(self):
        now = timezone.now()
        Appointment.objects.all().delete()
        self.appointment(startsAt=now + timedelta(hours=25))
        self.appointment(startsAt=now - timedelta(hours=1))
        self.appointment(startsAt=now + timedelta(hours=1), status=False)
        self.appointment()
        self.appointment(patient=self.new_patient("olga"), startsAt=now + timedelta(hours=1))  # gave no address
        self.send()
        self.assertEqual(mail.outbox, [])

    def test_tries_again_when_sending_fails(self):
        with mock.patch("hospital.reminders.EmailMessage.send", side_effect=ConnectionRefusedError):
            with self.assertLogs("hospital.reminders"):
                self.assertIn("sent: 0", self.send())
        self.assertIn("sent: 1", self.send())

    def test_nothing_is_sent_or_marked_without_email_setup(self):
        with self.settings(EMAIL_HOST_NAME=""):
            self.assertIn("not set up", self.send())
        self.soon.refresh_from_db()
        self.assertIsNone(self.soon.remindedAt)

    def test_dashboards_show_what_is_coming_up(self):
        self.appointment(description="x", startsAt=timezone.now() + timedelta(days=8))
        for username, other in (("pat", "with Dr Dora"), ("dora", "with Pat")):
            with self.subTest(user=username):
                self.login(username)
                self.assertContains(
                    self.client.get(reverse(f"{'patient' if username == 'pat' else 'doctor'}-dashboard")),
                    other,
                    count=1,
                )

    def test_people_choose_their_own_address(self):
        self.login("pat")
        url = reverse("my-account")
        self.assertContains(self.client.post(url, {"email": "wrong"}), "alert-danger")
        self.assertContains(self.client.post(url, {"email": "new@example.org"}, follow=True), "is saved")
        self.assertEqual(User.objects.get(username="pat").email, "new@example.org")
        self.assertContains(self.client.post(url, {"email": ""}, follow=True), "no reminders")

    def test_calendar_file(self):
        url = reverse("appointment-calendar", args=[self.soon.pk])
        self.new_patient("olga")
        self.new_doctor("dan")
        for username, status in ((None, 302), ("olga", 404), ("dan", 404), ("ada", 404), ("pat", 200), ("dora", 200)):
            with self.subTest(user=username):
                self.client.logout()
                if username:
                    self.login(username)
                self.assertEqual(self.client.get(url).status_code, status)
        self.login("pat")
        text = self.client.get(url).content.decode()
        self.assertIn(f"DTSTART:{self.soon.startsAt:%Y%m%dT%H%M%SZ}\r\n", text)
        self.assertIn("SUMMARY:Appointment with Dr Dora\r\n", text)
        self.assertEqual(text.count("BEGIN:VALARM"), 2)
        self.assertNotIn("Private", text.replace("CLASS:PRIVATE", ""))
        self.soon.startsAt = None
        self.soon.save()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_calendar_lines_follow_the_standard(self):
        line = "SUMMARY:" + "Łódź; " * 30
        folded = reminders.fold(line)
        self.assertTrue(all(len(part.encode()) <= 75 for part in folded.split("\r\n")))
        self.assertEqual(folded.replace("\r\n ", ""), line)
        self.assertIn(r"with a\, b\; c\\", reminders.calendar_file(self.soon, "a, b; c\\"))


class MoneyTests(SimpleTestCase):
    def test_any_currency(self):
        self.assertGreater(len(money.CURRENCIES), 140)
        self.assertNotIn("DEM", money.CURRENCIES)
        for currency, shown, plain in (
            ("GBP", "£1,234.50", "1234.50"),
            ("INR", "₹1,234.50", "1234.50"),
            ("EUR", "€1,234.50", "1234.50"),
            ("KWD", "KWD1,234.500", "1234.500"),
        ):
            with self.subTest(currency=currency):
                self.assertEqual(money.show(Decimal("1234.5"), currency).replace("\xa0", ""), shown)
                self.assertEqual(money.plain(Decimal("1234.5"), currency), plain)


class CurrencyTests(RecordTestCase):
    def setUp(self):
        super().setUp()
        User.objects.create_superuser("root", password=PASSWORD)
        self.login("root")

    def discharge(self, **charges):
        charges = {"roomCharge": 1, "doctorFee": "12.50", "medicineCost": 0, "OtherCharge": 0, **charges}
        return self.client.post(reverse("discharge-patient", args=[self.patient.pk]), charges)

    def test_pounds_unless_the_owner_chooses_another(self):
        self.assertContains(self.discharge(), "£12.50")
        self.assertContains(
            self.client.post(reverse("currency"), {"currency": "JPY"}, follow=True), "currency is saved"
        )
        self.assertContains(self.discharge(doctorFee="12.50"), "alert-danger")  # yen have no decimals
        self.assertContains(self.discharge(doctorFee="700"), "JP¥700")
        self.assertEqual([i.currency for i in PatientDischargeDetails.objects.order_by("id")], ["GBP", "JPY"])
        for wrong in ("", "XXX", "DEM"):
            self.assertContains(
                self.client.post(reverse("currency"), {"currency": wrong}, follow=True), "from the list"
            )
        self.assertEqual(SiteSettings.get().currency, "JPY")

    def test_old_invoices_keep_their_currency(self):
        PatientDischargeDetails.objects.create(
            patientId=self.patient.pk,
            patientName="Pat",
            assignedDoctorName="Dora",
            address="x",
            admitDate=date.today(),
            releaseDate=date.today(),
            daySpent=0,
            roomCharge=0,
            medicineCost=0,
            doctorFee=5,
            OtherCharge=0,
            total=5,
            currency="INR",
        )
        self.login("pat")
        self.assertContains(self.client.get(reverse("patient-discharge")), "Total : ₹5.00")

    def test_only_the_owner_changes_the_currency(self):
        self.login("ada")
        self.client.post(reverse("currency"), {"currency": "JPY"})
        self.assertEqual(SiteSettings.get().currency, "GBP")
