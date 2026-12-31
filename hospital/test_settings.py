# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Tests for the settings page: documents, theme, backup, import and updates."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import zipfile
from datetime import date
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.urls import reverse

from . import backup, documents, updates
from .models import Appointment, Doctor, Patient, PatientDischargeDetails, SiteSettings
from .tests import PASSWORD, PIXEL, HospitalTestCase, picture


class SettingsTestCase(HospitalTestCase):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        override = override_settings(BACKUP_DIR=os.path.join(self.folder, "backups"))
        override.enable()
        self.addCleanup(override.disable)
        User.objects.create_superuser("root", password=PASSWORD)


class AboutTests(SettingsTestCase):
    def test_everyone_can_choose_a_theme_and_read_about_icare(self):
        for username in (None, "ada", "dora", "pat", "root"):
            with self.subTest(user=username):
                if username:
                    self.login(username)
                page = self.client.get(reverse("settings"))
                for text in (
                    'value="system"',
                    'value="light"',
                    'value="dark"',
                    "js/theme.js",
                    documents.current_version(),
                    "/whats-new",
                    "/privacy-policy",
                    "/free-software",
                    "Source code",
                    "Report a problem",
                ):
                    self.assertContains(page, text)

    def test_whats_new_comes_from_the_changelog(self):
        page = self.client.get(reverse("whats-new"))
        self.assertContains(page, "<summary>v1.0.0</summary>", html=True)
        self.assertContains(page, "Three kinds of account")

    def test_changelog_with_several_versions(self):
        text = "Intro\n# [v2.0.0](https://x.example)\n## Fixes\n- [Two](https://x.example)\n# [v1.0.0](y)\n- One\n"
        with mock.patch("hospital.documents.read", return_value=text):
            versions = documents.changelog.__wrapped__()
        self.assertEqual([v["version"] for v in versions], ["v2.0.0", "v1.0.0"])
        self.assertIn("Two", versions[0]["html"])
        self.assertNotIn("href", versions[0]["html"])
        self.assertNotIn("One", versions[0]["html"])

    def test_missing_documents_do_not_break_the_pages(self):
        with override_settings(BASE_DIR=self.folder):
            self.assertEqual(self.client.get(reverse("privacy-policy")).status_code, 200)
            self.assertEqual(documents.changelog.__wrapped__(), [])
        with mock.patch("hospital.documents.changelog", return_value=[]):
            self.assertEqual(documents.current_version(), "v0.0.0")
            self.assertContains(self.client.get(reverse("whats-new")), "without its list of changes")

    def test_privacy_policy_and_licence_are_shown_in_full(self):
        self.assertContains(self.client.get(reverse("privacy-policy")), "Medical disclaimer")
        self.assertContains(self.client.get(reverse("free-software")), "Permission is hereby granted")


class OwnerOnlyTests(SettingsTestCase):
    actions = ("download-backup", "import-backup", "auto-update", "check-updates")

    def test_only_the_site_owner_sees_and_uses_backup_and_updates(self):
        with mock.patch("hospital.updates.newer_release") as check, mock.patch("hospital.backup.create") as create:
            for username in (None, "ada", "dora", "pat"):
                self.client.logout()
                if username:
                    self.login(username)
                self.assertNotContains(self.client.get(reverse("settings")), "backup")
                for name in self.actions:
                    with self.subTest(user=username, action=name):
                        self.assertRedirects(self.client.post(reverse(name)), f"/settings?next={reverse(name)}")
            check.assert_not_called()
            create.assert_not_called()

    def test_links_cannot_trigger_them(self):
        self.login("root")
        for name in self.actions:
            with self.subTest(action=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 405)


class BackupTests(SettingsTestCase):
    def setUp(self):
        super().setUp()
        self.patient.profile_pic = picture()
        self.patient.save()
        Appointment.objects.create(
            patientId=self.patient.user_id, doctorId=self.doctor.user_id, description="Łódź", status=True
        )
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
        )
        self.login("root")

    def download(self):
        response = self.client.post(reverse("download-backup"))
        self.assertRegex(response["Content-Disposition"], r'filename="icare-[0-9-]+\.backup"')
        return b"".join(response.streaming_content)

    def upload(self, content):
        file = SimpleUploadedFile("my.backup", content)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("import-backup"), {"file": file}, follow=True)

    def changed(self, content, name, change):
        """The same backup with one of its files changed."""
        result = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(content)) as old, zipfile.ZipFile(result, "w") as new:
            for entry in old.namelist():
                new.writestr(entry, change(old.read(entry)) if entry == name else old.read(entry))
        return result.getvalue()

    def test_import_brings_everything_back(self):
        site_id = SiteSettings.get().site_id
        SiteSettings.objects.update(currency="EUR")
        saved = self.download()
        SiteSettings.objects.update(currency="GBP", site_id="00000000-0000-4000-8000-000000000001")
        storage, name = self.patient.profile_pic.storage, self.patient.profile_pic.name
        with self.captureOnCommitCallbacks(execute=True):
            self.patient.user.delete()
            self.doctor.user.delete()
        Appointment.objects.all().delete()
        PatientDischargeDetails.objects.all().delete()
        self.make_user("later", "PATIENT")
        self.assertFalse(storage.exists(name))

        self.assertContains(self.upload(saved), "Backup imported")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(User.objects.filter(username="later").exists())
        self.assertEqual(Doctor.objects.get().user.username, "dora")
        patient = Patient.objects.get()
        self.assertEqual((patient.pk, patient.assignedDoctorId), (self.patient.pk, self.doctor.user_id))
        self.assertEqual(Appointment.objects.get().description, "Łódź")
        self.assertEqual(PatientDischargeDetails.objects.get().total, 5)
        self.assertEqual((SiteSettings.get().currency, SiteSettings.get().site_id), ("EUR", site_id))
        with storage.open(name) as file:
            self.assertEqual(file.read(), PIXEL)
        for username in ("dora", "pat"):  # passwords and roles too
            self.login(username)
            self.assertEqual(self.client.get("/afterlogin").status_code, 302)
        self.make_user("new", "PATIENT")  # new records get unused numbers

        copies = os.listdir(os.path.join(self.folder, "backups"))
        self.assertEqual(len(copies), 1)
        path = os.path.join(self.folder, "backups", copies[0])
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path, "rb") as file:
            self.assertIn("later", str([r.object for r in backup.read(file)[0]]))

    def test_bad_files_change_nothing(self):
        good = self.download()

        def records(change):
            def apply(data):
                return json.dumps(change(json.loads(data))).encode()

            return self.changed(good, "data.json", apply)

        def picture_name(name):
            def change(items):
                for item in items:
                    if item["model"] == "hospital.patient":
                        item["fields"]["profile_pic"] = name
                return items

            return change

        picture_entry = f"media/{self.patient.profile_pic.name}"
        bad = {
            "not a zip": (b"hello", "not an iCare backup"),
            "cut off": (good[:-200], "not an iCare backup"),
            "other application": (
                self.changed(good, "manifest.json", lambda _: b'{"app": "x", "format": 1}'),
                "not an iCare backup",
            ),
            "newer": (
                self.changed(good, "manifest.json", lambda _: b'{"app": "iCare", "format": 99}'),
                "newer version",
            ),
            "no owner": (
                records(lambda items: [i for i in items if i["fields"].get("username") != "root"]),
                "site owner",
            ),
            "other records": (
                records(lambda items: items + [{"model": "hospital.sitesettings", "pk": 1, "fields": {}}]),
                "do not belong",
            ),
            "climbing path": (records(picture_name("profile_pic/PatientProfilePic/../../x.gif")), "unsafe name"),
            "other folder": (records(picture_name("../iCare/settings.py")), "unsafe name"),
            "not a picture": (self.changed(good, picture_entry, lambda _: b"<script>"), "damaged"),
            "double user": (
                records(lambda items: items + [{**i, "pk": 999} for i in items if i["model"] == "auth.user"]),
                "do not fit",
            ),
        }
        for name, (content, message) in bad.items():
            with self.subTest(file=name):
                self.assertContains(self.upload(content), message)
                self.assertEqual((User.objects.count(), Patient.objects.count()), (4, 1))
        self.assertContains(self.client.post(reverse("import-backup"), follow=True), "Choose a .backup file")

    def test_huge_files_are_refused(self):
        with mock.patch("hospital.backup.MAX_BYTES", 10):
            self.assertContains(self.upload(self.download()), "too large")

    def test_commands(self):
        output = io.StringIO()
        call_command("backup", stdout=output)
        path = output.getvalue().split(maxsplit=1)[1].strip()
        Appointment.objects.all().delete()
        call_command("restore", path, stdout=output)
        self.assertEqual(Appointment.objects.count(), 1)
        for wrong in ("/does/not/exist", __file__):
            with self.assertRaises(CommandError):
                call_command("restore", wrong)


def github(answer):
    """Pretend GitHub answers this instead of asking it."""
    if isinstance(answer, Exception):
        return mock.patch("urllib.request.urlopen", side_effect=answer)
    return mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(answer).encode()))


class UpdateCheckTests(SettingsTestCase):
    def setUp(self):
        super().setUp()
        self.login("root")

    def press(self, **data):
        return self.client.post(reverse("check-updates"), data, follow=True)

    def test_new_version_is_offered_and_installed_only_when_asked(self):
        with mock.patch("hospital.updates.start_in_background") as install:
            with github({"tag_name": "v99.0.0"}):
                self.assertContains(self.press(), "Install update")
            install.assert_not_called()
            with github({"tag_name": "v99.0.0"}):
                self.assertContains(self.press(install="yes"), "Installing v99.0.0")
            install.assert_called_once()

    def test_automatic_updates_install_after_the_check(self):
        self.assertFalse(SiteSettings.get().auto_update)
        self.client.post(reverse("auto-update"), {"auto_update": "on"})
        self.assertContains(self.client.get(reverse("settings")), 'name="auto_update" checked')
        with mock.patch("hospital.updates.start_in_background") as install, github({"tag_name": "v99.0.0"}):
            self.press()
        install.assert_called_once()
        self.client.post(reverse("auto-update"))
        self.assertFalse(SiteSettings.get().auto_update)

    def test_nothing_to_install(self):
        not_found = urllib.error.HTTPError("x", 404, "", {}, None)
        for answer in ({"tag_name": documents.current_version()}, {"tag_name": "v0.0.1"}, not_found):
            with self.subTest(answer=answer), github(answer):
                self.assertContains(self.press(), "up to date")

    def test_problems_are_explained(self):
        for answer, message in (
            (urllib.error.HTTPError("x", 500, "", {}, None), "error 500"),
            (urllib.error.URLError("no"), "Could not reach"),
            ({}, "Could not reach"),
            ({"tag_name": "--upload-pack=evil"}, "not a version number"),
        ):
            with self.subTest(answer=answer), github(answer):
                self.assertContains(self.press(), message)

    def test_nobody_is_contacted_without_asking(self):
        with github({"tag_name": "v99.0.0"}) as asked:
            self.client.get(reverse("settings"))
            call_command("update", auto=True)
        asked.assert_not_called()

    def test_update_command(self):
        output = io.StringIO()
        with mock.patch("hospital.updates.install") as install:
            with github({"tag_name": "v99.0.0"}):
                call_command("update", check=True, stdout=output)
            install.assert_not_called()
            SiteSettings.objects.update_or_create(pk=1, defaults={"auto_update": True})
            with github({"tag_name": "v99.0.0"}):
                call_command("update", auto=True, stdout=output)
            install.assert_called_once_with("v99.0.0")
        self.assertIn("Updated to v99.0.0", output.getvalue())
        with github(urllib.error.URLError("no")):
            call_command("update", auto=True, stderr=io.StringIO())  # must not stop the website from starting
        with github(urllib.error.URLError("no")), self.assertRaises(CommandError):
            call_command("update")

    def test_builds_without_updates(self):
        """For application stores: no section, no addresses and no command."""
        code = (
            "import django; django.setup()\n"
            "from django.urls import reverse, NoReverseMatch\n"
            "from django.conf import settings\n"
            "assert not settings.SELF_UPDATE\n"
            "for name in ('auto-update', 'check-updates'):\n"
            "    try: reverse(name)\n"
            "    except NoReverseMatch: print('gone')\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env={**os.environ, "ICARE_SELF_UPDATE": "False", "DJANGO_SETTINGS_MODULE": "iCare.settings"},
        )
        self.assertEqual(done.stdout, "gone\ngone\n", done.stderr)
        with override_settings(SELF_UPDATE=False):
            self.assertNotContains(self.client.get(reverse("settings")), "pdates")
            call_command("update", auto=True)
            with self.assertRaises(CommandError):
                call_command("update")


class UpdateInstallTests(SettingsTestCase):
    """Installs a release from a real Git repository in a temporary folder."""

    def setUp(self):
        super().setUp()
        self.upstream, self.site = os.path.join(self.folder, "upstream"), os.path.join(self.folder, "site")
        os.mkdir(self.upstream)
        self.git(self.upstream, "init", "-q", "-b", "main")
        self.write(self.upstream, "requirement.txt", "# none\n")
        self.write(self.upstream, "manage.py", "open('migrated', 'w').close()\n")
        self.write(self.upstream, "version", "1")
        self.commit(self.upstream)
        self.git(self.folder, "clone", "-q", self.upstream, self.site)
        self.write(self.upstream, "version", "2")
        self.write(self.upstream, "requirement.txt", "# still none\n")
        self.commit(self.upstream)
        self.git(self.upstream, "tag", "-a", "v2.0.0", "-m", "x")
        override = override_settings(BASE_DIR=self.site, UPDATE_GIT_URL=self.upstream)
        override.enable()
        self.addCleanup(override.disable)

    def git(self, folder, *command):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.com",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "tag.gpgsign=false",
                *command,
            ],
            cwd=folder,
            check=True,
            capture_output=True,
        )

    def write(self, folder, name, text):
        with open(os.path.join(folder, name), "w") as file:
            file.write(text)

    def commit(self, folder):
        self.git(folder, "add", ".")
        self.git(folder, "commit", "-q", "-m", "x")

    def version(self):
        with open(os.path.join(self.site, "version")) as file:
            return file.read()

    def test_installs_the_release_after_saving_a_backup(self):
        updates.install("v2.0.0")
        self.assertEqual(self.version(), "2")
        self.assertTrue(os.path.exists(os.path.join(self.site, "migrated")))
        self.assertTrue(os.listdir(os.path.join(self.folder, "backups"))[0].startswith("before-update"))

    def test_never_overwrites_changed_files(self):
        self.write(self.site, "version", "mine")
        with self.assertRaisesMessage(updates.UpdateError, "were changed"):
            updates.install("v2.0.0")
        self.assertEqual(self.version(), "mine")

    def test_never_replaces_own_commits(self):
        self.write(self.site, "version", "mine")
        self.commit(self.site)
        with self.assertRaisesMessage(updates.UpdateError, 'local commits'):
            updates.install("v2.0.0")
        self.assertEqual(self.version(), "mine")

    def test_failed_packages_leave_the_old_version(self):
        self.write(self.upstream, "requirement.txt", "./does-not-exist\n")
        self.commit(self.upstream)
        self.git(self.upstream, "tag", "v3.0.0")
        with self.assertRaisesMessage(updates.UpdateError, "packages could not be installed"):
            updates.install("v3.0.0")
        self.assertEqual(self.version(), "1")

    def test_missing_release_or_git(self):
        with self.assertRaisesMessage(updates.UpdateError, "download failed"):
            updates.install("v9.0.0")
        with override_settings(BASE_DIR=self.upstream), mock.patch("subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaisesMessage(updates.UpdateError, "not installed with Git"):
                updates.install("v2.0.0")

    def test_runs_separately_from_the_website(self):
        with mock.patch("subprocess.Popen") as started:
            updates.start_in_background()
        self.assertEqual(started.call_args.args[0][1:], ["manage.py", "update"])
        self.assertTrue(started.call_args.kwargs["start_new_session"])
