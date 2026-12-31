# [v1.0.0](https://github.com/ASPTechInc/iCare/tree/v1.0.0) (2026-12-31)

First release of iCare, a free and open source hospital management website for administrators,
doctors and patients. It is written in Python with the Django framework.

## Features

- **Three kinds of account** - Admins, doctors and patients each have a separate login and dashboard.
- **Approval** - Doctors and patients can use the site only after an admin approves them.
- **Doctors** - Admins can add, approve, reject, update and delete doctors and list their specialisations.
- **Patients** - Admins can admit, approve, reject, update and discharge patients.
- **Appointments** - Patients request appointments, admins book or approve them and doctors delete them once attended.
- **Invoices** - Discharging a patient works out the bill, which can be downloaded as a PDF.
- **Search** - Doctors search their patients by name or symptom; patients search doctors by name or department.
- **Contact form** - Visitors can email the hospital.
- **My data** - Everyone can download the data stored about them as a JSON file and change their password.
- **Settings and about** - What's new, the privacy policy and the licence can be read on the website. It links to the source code and to reporting a problem.
- **Appointment times** - Appointments have a date and time, admins can change it and a doctor cannot be booked twice at once.
- **Reminders** - On the dashboard, by email for those who add their address and in calendar applications.
- **Any currency** - Invoices are in British pounds unless the site owner chooses another currency. Existing invoices stay in rupees.
- **Open health data** - Export and import records as HL7 FHIR R4 or HL7 v2. Patients can download their FHIR record.
- **Themes** - Light, dark or the same as your device.
- **Backup and import** - The site owner can save everything in one `.backup` file and import it again.
- **Automatic updates** - Off by default. The site owner can let iCare install new versions as soon as a check finds one. Application stores can leave this out.
- **Phones** - Logged-in pages now fit small screens.
- **No outside services** - iCare serves all its styles, icons, fonts and scripts and tells browsers to block the rest.
- **Any email provider** - The contact form is set up in `.env` and no longer tied to Gmail.
- **Docker** - `docker compose up` sets up and runs the website for development.

## Upgrades

- Django 3.0.5 to 6.1.4, which needs Python 3.12 or newer.
- django-widget-tweaks 1.4.8 to 1.7.0 and sqlparse 0.3.1 to 0.6.1.
- Times are now shown in UK time instead of UTC. Set `ICARE_TIME_ZONE` for another time zone.
- Every page now uses Bootstrap 5.3.9 instead of a mix of versions 3 and 4. jQuery is gone because nothing needs it.
- xhtml2pdf is now pinned (0.2.29) and Pillow (13.0.0), which profile pictures need, is now listed.

## Security

- Invoices can be downloaded only by admins and the patient they belong to.
- Only an existing admin can add another admin. Create the first one with `python manage.py createsuperuser`.
- Doctors and patients can no longer approve themselves when signing up or open their pages before approval.
- The secret key is no longer in the source code. Each copy of iCare makes a new one in `.env`, which Git ignores.
- Approving, rejecting and deleting now need a button press on the website, so a link elsewhere cannot trigger them.
- Profile pictures are shown only to the person, their doctors and admins; patients also see doctors' pictures. They are deleted with the account.
- Passwords that are easy to guess are refused when an account is made.
- Doctors can delete only their appointments and no longer see discharged patients of a doctor with the same first name.

## Fixes

- Opening a page that needs a login while logged out now shows the login page instead of a server error.
- The doctor specialisation page now opens on Linux.
- Pages now show a placeholder instead of failing when a doctor or patient has no profile picture.
- A doctor's appointment lists show each appointment with the right patient.
- Updating a patient no longer resets the admission date, which made the room charge too low.
- Updating a doctor or patient keeps their password unless a new one is entered and the form shows the current details.
- Opening a search page without a search word lists everyone instead of failing.
- Forms say what is wrong instead of silently discarding what was typed.
- Invoices show Latin, Greek and Cyrillic letters. Phone numbers from any country are accepted at sign-up.
- A patient's dashboard and discharge still work after their doctor is deleted.
- Patient details are no longer printed to the server's log when a patient views their invoice.
