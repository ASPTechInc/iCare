# Security policy

## Supported versions

Security fixes are made against the latest release and the `main` branch.

## Before you host iCare

iCare is a learning project. It has not had a security audit and its default settings are for
development only. Do not use it for real patient records. If you put it on a network:

- keep the secret key private. It is `ICARE_SECRET_KEY`, set in the environment or in `.env`, which Git
  ignores. While debug is on, iCare makes a random one; with debug off it will not start without one
- if you ran iCare before the key left `iCare/settings.py`, restart it with a new key: the old one is still
  in the Git history, so never use it again
- set `ICARE_DEBUG=False` and list your domain in `ICARE_ALLOWED_HOSTS`
- review the login and permission checks yourself; tests cover them, but nobody has audited them
- serve the site over HTTPS, from a production server rather than `runserver` or the included `compose.yaml`
- never commit `db.sqlite3`, `media/`, `.backup` files or your email password
- keep exported HL7 files (`.json`, `.hl7`) as safe as backups and import only files from systems you trust
- keep `.backup` files somewhere safe: they hold all health data and are not encrypted
- decide who you trust with updates: with automatic updates on, a new release on GitHub runs on your server

Django's [deployment checklist](https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/)
covers the rest.

## Reporting a vulnerability

If you discover a security issue, please report it privately and responsibly.

Use GitHub's private vulnerability reporting for this repository:
https://github.com/ASPTechInc/iCare/security/advisories/new

Please do not open a public GitHub issue for security vulnerabilities.

## Scope

iCare stores accounts, medical details and invoices on the server that hosts it, so the most
relevant issues are ones that could expose or change them, for example:

- someone who is not logged in opening pages or files that belong to a user
- a patient or doctor seeing or changing records that are not theirs or gaining admin access
- malformed input (sign-up details, symptoms, search text, uploaded pictures) running code in a
  browser or on the server or corrupting the database
- vulnerable versions of the packages in `requirement.txt`

Issues that require access to the server itself are generally out of scope.

## What to include

When reporting, include:

- a clear description of the vulnerability
- steps to reproduce it
- the affected version or commit
- potential impact
- any suggested mitigation or fix

Please use made-up accounts and do not include real patient data.

## Response expectations

We aim to acknowledge valid reports within 5 business days and to provide a
clear remediation plan when possible.

## Disclosure policy

We ask reporters to allow a reasonable time for a fix to be developed and
released before public disclosure. We will coordinate responsibly to avoid
exposing users to unnecessary risk.
