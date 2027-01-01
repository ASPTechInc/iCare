<a id="top"></a>

# iCare

<img alt="Logo" src="assets/images/icon.png" width="120" height="120" />

[![Open Source](https://img.shields.io/badge/Open%20Source-MIT%20License-green.svg)](LICENSE)

![Continuous Integration](https://github.com/ASPTechInc/iCare/actions/workflows/ci.yml/badge.svg)

## Table of contents

- [Overview](#overview)
- [Features](#features)
  - [Admin](#admin)
  - [Doctor](#doctor)
  - [Patient](#patient)
  - [Everyone](#everyone)
  - [Site owner](#site-owner)
  - [Freedom and privacy](#freedom-and-privacy)
- [Future improvements](#future-improvements)
- [Screenshots](#screenshots)
  - [Public pages](#public-pages)
  - [Admin pages](#admin-pages)
  - [Doctor pages](#doctor-pages)
  - [Patient pages](#patient-pages)
  - [Account and settings](#account-and-settings)
  - [Dark theme](#dark-theme)
  - [On a phone](#on-a-phone)
- [Technologies used](#technologies-used)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Running application](#running-application)
  - [Run on a computer](#run-on-a-computer)
  - [Run with Docker instead](#run-with-docker-instead)
  - [Upgrade an older copy](#upgrade-an-older-copy)
  - [Settings](#settings)
  - [First steps in the website](#first-steps-in-the-website)
  - [Open on a phone](#open-on-a-phone)
  - [Set up the Contact Us page](#set-up-the-contact-us-page)
  - [Time zone and appointment reminders](#time-zone-and-appointment-reminders)
  - [Currency](#currency)
  - [Exchange records with other systems](#exchange-records-with-other-systems)
  - [Back up and import](#back-up-and-import)
  - [Updates](#updates)
- [Testing the application](#testing-the-application)
- [Known limitations](#known-limitations)
- [Data and privacy](#data-and-privacy)
- [Fastlane metadata](#fastlane-metadata)
- [Contributing and documentation](#contributing-and-documentation)
- [Licence](#licence)
- [Attribution](#attribution)
- [Support](#support)

---

[Go to bottom](#bottom)

## Overview

iCare is a hospital management website written in Python with Django. Hospital administrators, doctors
and patients each have a separate account and dashboard for managing admissions, appointments and
invoices.

It is a learning project, not certified medical software. Do not use it for real patient records.

---

## Features

### Admin

- Log in and add accounts for other admins
- Register, view, update, approve, reject and delete doctors, including those who applied to join the hospital
- Admit, view, update, approve, reject, discharge and delete patients
- Set a new password for a doctor or patient who forgot theirs
- List doctors by specialisation
- Generate invoices from the room charge, doctor's fee, medicine cost and other charges and download them as PDF documents
- View, book, approve and reject appointments, including those requested by patients and change their time. A doctor
  cannot have two approved appointments at once

### Doctor

- Apply to join the hospital, then log in once an admin has approved the application
- View the patients assigned by the admin, with their symptoms, mobile number and address and search them by name or symptom
- View a list of their patients whom the admin has discharged
- View their approved appointments with date and time, soonest first
- Delete appointments after attending to them

### Patient

- Create an account to be admitted to the hospital, then log in once an admin has approved it
- View the assigned doctor's specialisation, mobile number and address
- Search for doctors by name or department
- Book an appointment for a date and time, which an admin approves and check whether it is pending or confirmed
- View and download the invoice as a PDF document after being discharged

### Everyone

- Get appointment reminders: on the dashboard, by email if you add your address and in your calendar application
- Download a copy of your data as a JSON file, even while waiting for approval
- Patients can take their health record with them in the HL7 FHIR format
- Change your password
- Choose the light theme, the dark theme or the one your device uses
- Read what's new, the privacy policy and the licence inside the website and find the source code or report a problem
- Send the hospital a message from the contact page

### Site owner

The account made with `createsuperuser` can also, under **Settings**:

- Download everything as one `.backup` file and import it again, on this or another server
- Check for new versions and turn on automatic updates (off by default)
- Choose the currency of invoices, from every currency in use. It is British pounds until changed
- Exchange records with other health systems as HL7 FHIR R4 or HL7 v2 files

### Freedom and privacy

- No outside services: iCare serves all its styles, icons, fonts and scripts, so it also works without internet access
- Browsers are told to block anything from other websites (Content Security Policy)
- No trackers, analytics or adverts
- A **Licence** page with the licence of everything used. Only the source code, reporting a problem and the developer's
  GitHub page are links to another website
- Profile pictures are shown only to the people who may see them
- Works with any email provider and with none

---

## Future improvements

Ideas for later versions. [Contributions](CONTRIBUTING.md) are welcome.

- **Translations** of the website, including languages written from right to left
- **Invoices in every alphabet**, such as Arabic, Chinese and Hindi
- **Password reset by email**
- **Encrypted backups**, protected with a password
- **Limits on login attempts** and two-step login
- **A ready-made setup for live sites**, with a production server and HTTPS
- **Accessibility review** with screen reader users

---

## Screenshots

The people in the screenshots are made up.

After changing the website, retake them and those of the store listing with one command:

```bash
npm run screenshots
```

It runs the website with a made-up hospital in a temporary folder, so your database is not used. It needs
Node.js 22, Chrome or Chromium, `pdftoppm` (from Poppler) and the packages in `requirement.txt`. The pages are
listed in [`scripts/screenshots.mjs`](scripts/screenshots.mjs) and the hospital is in
[`scripts/example_hospital.py`](scripts/example_hospital.py).

### Public pages

|                            **Homepage**                            |                              **About us**                              |                              **Contact us**                              |                              **Doctor sign-up**                             |
| :----------------------------------------------------------------: | :--------------------------------------------------------------------: | :----------------------------------------------------------------------: | :-------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/home-screen-light.png" /> | <img src="assets/screenshots/light-theme/about-us-screen-light.png" /> | <img src="assets/screenshots/light-theme/contact-us-screen-light.png" /> | <img src="assets/screenshots/light-theme/doctor-signup-screen-light.png" /> |

### Admin pages

|                              **Admin dashboard**                              |                               **Doctor list**                               |                               **Patient list**                               |                              **Approve doctors**                              |
| :---------------------------------------------------------------------------: | :-------------------------------------------------------------------------: | :--------------------------------------------------------------------------: | :---------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/admin-dashboard-screen-light.png" /> | <img src="assets/screenshots/light-theme/admin-doctors-screen-light.png" /> | <img src="assets/screenshots/light-theme/admin-patients-screen-light.png" /> | <img src="assets/screenshots/light-theme/admin-approvals-screen-light.png" /> |

|                                 **Appointments**                                 |                            **Discharge a patient**                            |                            **PDF invoice**                            |
| :------------------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :-------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/admin-appointments-screen-light.png" /> | <img src="assets/screenshots/light-theme/admin-discharge-screen-light.png" /> | <img src="assets/screenshots/light-theme/invoice-screen-light.png" /> |

|                        **Change an appointment's time**                        |
| :----------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/admin-reschedule-screen-light.png" /> |

### Doctor pages

|                              **Doctor dashboard**                              |                            **Patients and search**                            |                                  **Appointments**                                 |                             **Discharged patients**                             |
| :----------------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :-------------------------------------------------------------------------------: | :-----------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/doctor-dashboard-screen-light.png" /> | <img src="assets/screenshots/light-theme/doctor-patients-screen-light.png" /> | <img src="assets/screenshots/light-theme/doctor-appointments-screen-light.png" /> | <img src="assets/screenshots/light-theme/doctor-discharged-screen-light.png" /> |

### Patient pages

|                              **Patient dashboard**                              |                              **Book appointment**                             |                               **Find a doctor**                               |                            **Discharge and invoice**                            |
| :-----------------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :-----------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/patient-dashboard-screen-light.png" /> | <img src="assets/screenshots/light-theme/patient-booking-screen-light.png" /> | <img src="assets/screenshots/light-theme/patient-doctors-screen-light.png" /> | <img src="assets/screenshots/light-theme/patient-discharge-screen-light.png" /> |

|                           **Appointments and calendar**                            |
| :--------------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/patient-appointments-screen-light.png" /> |

### Account and settings

|                        **My account and my data**                        |                              **Change password**                              |                         **Settings and about**                         |
| :----------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :--------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/my-account-screen-light.png" /> | <img src="assets/screenshots/light-theme/change-password-screen-light.png" /> | <img src="assets/screenshots/light-theme/settings-screen-light.png" /> |

|                        **Backup and import**                         |                         **Automatic updates**                         |
| :------------------------------------------------------------------: | :-------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/backup-screen-light.png" /> | <img src="assets/screenshots/light-theme/updates-screen-light.png" /> |

|                              **What's new**                             |                              **Privacy policy**                              |                                 **Licence**                                 |
| :---------------------------------------------------------------------: | :--------------------------------------------------------------------------: | :-------------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/whats-new-screen-light.png" /> | <img src="assets/screenshots/light-theme/privacy-policy-screen-light.png" /> | <img src="assets/screenshots/light-theme/free-software-screen-light.png" /> |

|                              **Currency**                              |               **Exchange records (HL7 FHIR and HL7 v2)**               |
| :--------------------------------------------------------------------: | :--------------------------------------------------------------------: |
| <img src="assets/screenshots/light-theme/currency-screen-light.png" /> | <img src="assets/screenshots/light-theme/exchange-screen-light.png" /> |

### Dark theme

|                           **Homepage**                           |                             **Admin dashboard**                             |                             **Doctor dashboard**                             |                             **Patient dashboard**                             |
| :--------------------------------------------------------------: | :-------------------------------------------------------------------------: | :--------------------------------------------------------------------------: | :---------------------------------------------------------------------------: |
| <img src="assets/screenshots/dark-theme/home-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/admin-dashboard-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/doctor-dashboard-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/patient-dashboard-screen-dark.png" /> |

|                              **Patient list**                              |                           **Discharge and invoice**                           |                        **Settings and about**                        |                             **What's new**                            |
| :------------------------------------------------------------------------: | :---------------------------------------------------------------------------: | :------------------------------------------------------------------: | :-------------------------------------------------------------------: |
| <img src="assets/screenshots/dark-theme/admin-patients-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/patient-discharge-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/settings-screen-dark.png" /> | <img src="assets/screenshots/dark-theme/whats-new-screen-dark.png" /> |

### On a phone

|                                 **Homepage**                                |                            **Patient dashboard**                            |                             **Book appointment**                            |                                **Dark theme**                               |                            **Settings and about**                           |
| :-------------------------------------------------------------------------: | :-------------------------------------------------------------------------: | :-------------------------------------------------------------------------: | :-------------------------------------------------------------------------: | :-------------------------------------------------------------------------: |
| <img src="fastlane/metadata/android/en-GB/images/phoneScreenshots/1.png" /> | <img src="fastlane/metadata/android/en-GB/images/phoneScreenshots/2.png" /> | <img src="fastlane/metadata/android/en-GB/images/phoneScreenshots/3.png" /> | <img src="fastlane/metadata/android/en-GB/images/phoneScreenshots/4.png" /> | <img src="fastlane/metadata/android/en-GB/images/phoneScreenshots/5.png" /> |

---

## Technologies used

- [Python](https://www.python.org/) and [Django](https://www.djangoproject.com/)
- [SQLite](https://www.sqlite.org/) for the database
- [Bootstrap](https://getbootstrap.com/) 5 and [Font Awesome Free](https://fontawesome.com/) for the pages, both served by iCare itself
- [django-widget-tweaks](https://github.com/jazzband/django-widget-tweaks) for form fields
- [xhtml2pdf](https://github.com/xhtml2pdf/xhtml2pdf) for PDF invoices
- [Pillow](https://python-pillow.github.io/) for profile pictures
- [Babel](https://babel.pocoo.org/) for currencies
- [Python-Markdown](https://python-markdown.github.io/) to show the changelog and privacy policy on the website

---

## Project structure

```
manage.py                Django's command-line tool
compose.yaml, Dockerfile Run the website with Docker
.env.example             Settings you can copy to .env
requirement.txt          Python packages the website needs
requirement-dev.txt      Extra packages for testing, linting and auditing
package.json             Git hooks, formatting and shortcuts such as npm test
iCare/settings.py        Settings: database, email, installed applications
iCare/env.py             Reads the secret key and debug setting from .env
iCare/urls.py            The address of every page
hospital/models.py       Doctor, Patient, Appointment and PatientDischargeDetails
hospital/forms.py        Sign-up, update, appointment and contact forms
hospital/views.py        What each page does and who can open it
hospital/backup.py       Saves and imports .backup files
hospital/updates.py      Updates from GitHub; leave it out for application stores
hospital/money.py        Currencies
hospital/reminders.py    Appointment reminders and calendar files
hospital/exchange.py     Imports records from other systems; fhir.py and hl7v2.py read and write the formats
hospital/documents.py    Shows the changelog, privacy policy and licence on the website
hospital/management/     The backup, restore, send_reminders and update commands
hospital/migrations/     Database changes
hospital/tests.py        Tests of the main pages; the other test_*.py files cover one area each, such as test_security.py
templates/hospital/      HTML pages and the PDF invoice (download_bill.html)
static/                  Images, styles and scripts
static/vendor/           Bootstrap, Font Awesome and Noto Sans, served by iCare itself
assets/                  Logo and screenshots for this README
docs/                    Developer notes and other FOSS projects
fastlane/                Store-style descriptions
scripts/                 FOSS licence audit, screenshots and a helper for the npm scripts
.github/                 Issue and pull request templates, CI and release workflows
.husky/                  Git hooks
```

---

## Requirements

- [Python](https://www.python.org/downloads/) 3.12 or newer. On Windows, tick **Add to PATH** when installing it.
- [Node.js](https://nodejs.org/) 22.22.1 or newer, only if you want to change the code (for the git hooks and checks)

## Running application

### Run on a computer

1. Clone the project and go to its folder:

   ```bash
   git clone https://github.com/ASPTechInc/iCare.git
   cd iCare
   ```

2. Create a virtual environment and install the packages:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate    # Windows: .venv\Scripts\activate
   pip install -r requirement.txt
   ```

3. Create the database and start the website:

   ```bash
   python manage.py migrate
   python manage.py createsuperuser   # choose the first admin's username and password
   python manage.py runserver
   ```

4. Open http://127.0.0.1:8000/ in a browser.

> On Windows, use `py` instead of `python3` if `python3` is not found.

In VS Code, you can also start it from **Run and Debug** with **iCare: run website**.

### Run with Docker instead

With [Docker Compose](https://docs.docker.com/compose/install/) installed, you do not need Python. For example, to
install it on Ubuntu:

```bash
sudo apt install docker.io docker-compose-v2
```

Then, in the project folder:

```bash
docker compose up                                              # creates the database and starts the website
docker compose exec web python manage.py createsuperuser       # first time only, in a second terminal
```

Open http://127.0.0.1:8000/. Press Ctrl+C to stop; your data stays in the project folder.

If the page does not load while a VPN is on, the VPN may be blocking Docker. Allow local network access in the VPN's
settings (in Mullvad, **Local network sharing**).

### Upgrade an older copy

After downloading a newer version, for example with `git pull`, install its packages and update the database.

Without Docker, run this once, with the virtual environment active:

```bash
pip install -r requirement.txt
python manage.py migrate
```

With Docker, run this instead:

```bash
docker compose up --build
```

### Settings

iCare works without any settings. To change one, copy `.env.example` to `.env` and edit it. Git ignores `.env`
and iCare saves its secret key there on the first run.

### First steps in the website

1. Choose **Admin** and log in with the account you made with `createsuperuser`. Use **Add admin** at the
   top of the page to add other admins.
2. Add a doctor. A patient must be assigned to a doctor, so the hospital needs at least one before
   any patient can be admitted.
3. Add a patient or let patients sign up and approve them.

### Open on a phone

iCare has no Android or iOS application, but its pages work in a phone's browser. With the phone and computer
on the same Wi-Fi:

1. Find the computer's IP address, e.g. `192.168.1.20`.
2. Add it to `.env` in the project folder: `ICARE_ALLOWED_HOSTS=127.0.0.1,192.168.1.20`.
3. Run `python manage.py runserver 0.0.0.0:8000`.
4. Open `http://192.168.1.20:8000/` on the phone.

Anyone on that network can then open the website, so do this only on a network you trust.

### Set up the Contact Us page

Without any setup, messages are printed in the terminal that runs the website. To receive them by email, copy
`.env.example` to `.env` and fill in your provider's SMTP details. Any provider works, including a server you run:

```bash
ICARE_EMAIL_HOST=smtp.example.org
ICARE_EMAIL_PORT=587
ICARE_EMAIL_USER=hospital@example.org
ICARE_EMAIL_PASSWORD=your password
ICARE_CONTACT_EMAIL=reception@example.org
```

Some providers need an app password here instead of your normal one.

### Time zone and appointment reminders

Appointment times use UK time. For another time zone, set `ICARE_TIME_ZONE` in `.env`, for example `ICARE_TIME_ZONE=Asia/Kolkata`.

Dashboards show the appointments of the next seven days and each approved appointment can be added to a calendar application
(iCalendar file). To send reminder emails too:

1. Set up email as described [above](#set-up-the-contact-us-page).
2. Patients and doctors add their address under **My account**. Nobody gets emails without adding one.
3. With Docker, there is nothing else to do. Without Docker, run this command regularly, for example every 15 minutes with cron:

```bash
python manage.py send_reminders
```

Emails go out 24 hours before an appointment; `ICARE_REMINDER_HOURS` changes that. They give the time and the other
person's name, never what the appointment is about.

### Currency

Under **Settings**, the site owner chooses the currency of new invoices. Existing invoices keep the currency they were
made in; those from before iCare had currencies are in Indian rupees. Amounts are not converted.

### Exchange records with other systems

Under **Settings**, the site owner can export and import records in open health data formats:

| Format                                                                | Export                                                        | Import                              |
| --------------------------------------------------------------------- | ------------------------------------------------------------- | ----------------------------------- |
| [HL7 FHIR R4](https://hl7.org/fhir/R4/) (JSON)                         | Doctors, patients, symptoms, appointments, stays and invoices | Doctors, patients, symptoms and appointments |
| [HL7 v2](https://www.hl7.org/implement/standards/product_brief.cfm?product_id=185) (ADT messages) | Patients, their doctor and symptoms                           | Patients, their doctor and symptoms |

Importing only adds records; it never changes existing ones and importing a file twice adds nothing twice. An admin has
to approve every imported person and appointment. Imported people can log in once an admin sets a password for them under
**Update**. The files hold health data and are not encrypted.

This is an exchange of files, not a live connection: iCare has no FHIR server that other systems can query.

### Back up and import

Log in with the account made with `createsuperuser` and open **Settings**. **Download backup** saves accounts, records and
profile pictures in one `.backup` file. **Import backup** replaces everything on the website with such a file; iCare first
saves the current data in the `backups/` folder. Or use the terminal, for example to schedule backups:

```bash
python manage.py backup                        # saves a file in backups/
python manage.py restore backups/FILE.backup   # replaces everything with that file
```

A backup holds health data and is not encrypted, so keep it somewhere safe.

### Updates

Under **Settings**, the site owner can press **Check for updates** or turn on **Install new versions automatically**. Then
iCare installs a new release from GitHub as soon as a check finds one. It checks when the button is pressed and each time
it starts with Docker. Without Docker, schedule this command, for example daily with cron:

```bash
python manage.py update --auto     # does nothing while automatic updates are off
```

Updating needs a copy made with `git clone`. iCare saves a backup first and never overwrites files you changed. With
Docker, run `docker compose up --build` after an update that needs new packages.

**For application stores and Linux distributions**, such as F-Droid, which do not allow programs to update themselves: set
`ICARE_SELF_UPDATE=False` or leave out `hospital/updates.py`. The website then has no update section at all.

---

## Testing the application

```bash
pip install -r requirement-dev.txt
python manage.py test
```

To see how much of the code the tests run (CI requires at least 95%):

```bash
coverage run manage.py test
coverage report
```

To run every check that CI runs (formatting, lint, migrations, licences and tests), use
`npm install` once and then `npm run verify`.

---

## Known limitations

- At least one doctor must be in the hospital before a patient can be admitted.
- The settings are for development only and there has been no security audit. Read [SECURITY.md](SECURITY.md) before
  putting iCare on a network.

---

## Data and privacy

- Accounts, medical details, appointments and invoices are stored in `db.sqlite3` on the computer that runs the website.
- Uploaded profile pictures are stored in `media/` and copies of old data in `backups/`.
- Git ignores all of them, so they are not committed by accident.
- There are no analytics or adverts and pages load nothing from other websites.
- Everyone can download their data from **My account**.

See [PRIVACY_POLICY.md](PRIVACY_POLICY.md) for details.

---

## Fastlane metadata

`fastlane/metadata/android/en-GB/` holds iCare's title, descriptions and changelogs in the
[Fastlane](https://docs.fastlane.tools/getting-started/android/metadata/) format that F-Droid reads.
iCare is a website with no Android application, so it is not listed on F-Droid.

---

## Contributing and documentation

- [CONTRIBUTING.md](CONTRIBUTING.md): how to set up, check and submit changes
- [docs/DEVELOPER_NOTES.md](docs/DEVELOPER_NOTES.md): architecture, git hooks, dependency upgrades, releases
- [CHANGELOG.md](CHANGELOG.md), [SECURITY.md](SECURITY.md), [PRIVACY_POLICY.md](PRIVACY_POLICY.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- [Other FOSS projects](docs/FOSS_PROJECTS.md) by the same developer

---

## Licence

iCare is released under the [MIT Licence](LICENSE).

The project follows the [REUSE specification](https://reuse.software): [REUSE.toml](REUSE.toml) and the
headers in source files state each file's copyright and licence.

---

## Attribution

Design ideas were adopted from
[sumitkumar1503's Hospital Management project](https://github.com/sumitkumar1503/hospitalmanagement)
(MIT Licence, Copyright (c) 2020 sumit kumar).

`static/vendor/` holds unchanged copies of [Bootstrap](https://getbootstrap.com/) (MIT Licence),
[Font Awesome Free](https://fontawesome.com/) (icons CC BY 4.0, fonts OFL 1.1, code MIT) and
[Noto Sans](https://fonts.google.com/noto) (OFL 1.1). The sidebar icons are Font Awesome icons, made white.

---

## Support

Developed by [**ASPTechnologies Incorporation**](https://github.com/ASPTechInc 'GitHub ASPTechInc').
If you find iCare useful, consider
[Supporting the Developer](https://www.buymeacoffee.com/asptechinc).

[!["Buy Me A Coffee"](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/asptechinc)

[Back to top](#top)

<a id="bottom"></a>
