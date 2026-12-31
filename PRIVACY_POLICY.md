# Privacy policy

Last updated: 31-12-2026

iCare is a free and open source software (FOSS) hospital management website. This privacy policy
explains what data the software handles and how.

iCare is self-hosted: whoever installs it runs a separate copy and holds its data. The developer
runs no central service and receives none of it. **If you host iCare for other people, you are
responsible for their data** and for publishing a privacy policy that fits how you use it.

## Summary

- Admins, doctors and patients need an account.
- The data is stored on the server that hosts the site.
- iCare does not contain analytics, advertising or crash-reporting trackers.
- Pages load nothing from other companies' servers.
- You can download the data stored about you.
- iCare is a learning project. Do not use it for real patient records.

## Data the website stores

In the site's database (`db.sqlite3` by default):

- **Accounts**: first name, last name, username, a hashed password and when the account was
  created and last used.
- **Doctors**: address, mobile number, department, profile picture and approval status.
- **Patients**: address, mobile number, symptoms, assigned doctor, admission date, profile picture
  and approval status.
- **Appointments**: patient, doctor, date and time, day of booking, description, approval status and when a reminder
  was sent.
- **Email address**, only if you add one under **My account** to get reminders.
- **Identifiers from other systems**, such as a hospital number, for records that were imported.
- **Discharge records**: patient name, address, mobile number, symptoms, assigned doctor, admission
  and release dates and the charges on the invoice.

Symptoms, appointments and discharge records are health information.

Profile pictures are saved in the `media/` folder. A patient's picture is shown only to that patient, their
doctors and admins. A doctor's picture is shown to people with an approved account.

The theme you choose is kept in your browser and is not sent to the server.

## Who can see it

- **Admins** see all doctors, patients, appointments and invoices. Only an existing admin or whoever
  runs the server can create an admin account.
- **The site owner**, whoever runs the server, can also download a backup of everything and import one and
  export or import records in the HL7 formats to exchange them with other health systems.
- **Doctors** see the patients assigned to them, their appointments and their discharged patients.
- **Patients** see their details, appointments and invoice and the approved doctors' details.

See [SECURITY.md](SECURITY.md) for the limits of these protections.

## Cookies

iCare sets only the cookies it needs to work:

- `sessionid` keeps you logged in.
- `csrftoken` protects forms from being submitted by other websites.

## Other services

- **Appointment reminders**: if you add your email address, reminders are sent through the email provider the host chose.
  They give the time and the other person's name, not what the appointment is about. Remove your address to stop them.
- **Contact form**: your name, email address and message are emailed to the address the host
  configured, through the email provider they chose.
- **GitHub**: links to the source code, to reporting a problem and to the developer contact GitHub only when you
  click them. If the site owner checks for updates or turns on automatic updates, the server (not your browser)
  asks GitHub for the newest version. It sends nothing about the hospital or its users.

## Data retention and deletion

- Rejecting or deleting a doctor or patient deletes their account and profile. It also deletes
  their profile picture, but not their appointments or discharge records.
- Doctors can delete their appointments.
- Whoever hosts the site can delete the remaining records from Django's admin site (`/admin/`).
- Backups keep deleted data until the site owner deletes them, including the copies iCare saves in `backups/` before an
  import or update.

You can download a copy of your data from **My account**, as a JSON file. Patients can also
download their health record in the HL7 FHIR format to give to another hospital or application. Doctors' copies leave out their
appointments, because those are their patients' health data. To correct or delete your data, contact whoever
hosts the site you use.

## Children

iCare does not ask for a patient's age. Whoever hosts the site decides who may register.

## Medical disclaimer

iCare is not a medical device and does not diagnose or treat any condition. It only stores what
people type into it.

## Open source transparency

You can inspect the source code to verify how data is handled because iCare is FOSS:

- Repository: https://github.com/ASPTechInc/iCare

## Changes to this policy

This policy may be updated over time to reflect changes to the website. The latest version is always
kept in the official repository.

## Contact

For privacy questions about the software, open an issue at
https://github.com/ASPTechInc/iCare/issues (please do not include your personal data in it).
