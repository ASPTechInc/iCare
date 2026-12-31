## Table of Contents

- [Overview](#overview)
- [FOSS and privacy principles](#foss-and-privacy-principles)
- [Architecture](#architecture)
  - [Accounts and roles](#accounts-and-roles)
  - [Environment settings](#environment-settings)
  - [Data model](#data-model)
  - [Profile pictures](#profile-pictures)
  - [Money, appointment times and exchange](#money-appointment-times-and-exchange)
  - [Settings, backup and updates](#settings-backup-and-updates)
  - [Invoices](#invoices)
- [Useful commands for developers](#useful-commands-for-developers)
- [Git hooks](#git-hooks)
- [Using a different GitHub account from VS Code](#using-a-different-github-account-from-vs-code)
- [Upgrading dependencies](#upgrading-dependencies)
- [Fastlane metadata](#fastlane-metadata)
- [Updating version notes](#updating-version-notes)
- [Releasing the application](#releasing-the-application)
- [Testing GitHub workflows locally](#testing-github-workflows-locally)
- [Stop tracking files in Git](#stop-tracking-files-in-git)
- [Convert MP4 to GIF](#convert-mp4-to-gif)

---

## Overview

iCare is a Django website with one application, `hospital`. Pages are rendered on the server from the
templates in `templates/hospital/`; there is no separate front end or API. See the
[README](/README.md#project-structure) for the file layout and how to run it.

---

## FOSS and privacy principles

- iCare is released under the MIT licence and is based on an
  [MIT-licensed project by sumit kumar](https://github.com/sumitkumar1503/hospitalmanagement). Keep
  that credit in the README and in [REUSE.toml](/REUSE.toml).
- Every Python package must have a FOSS licence. `npm run licenses` checks this and CI runs it.
- Every file needs a copyright and licence. New source files carry an SPDX header; `REUSE.toml`
  covers the rest. Check with `reuse lint` (install it with `pipx install reuse`).
- Only add images you made or whose licence allows it and record their licence in `REUSE.toml`.
- No analytics, ads or trackers and nothing loaded from other websites. Put libraries in `static/vendor/`. The
  Content Security Policy in `iCare/settings.py` blocks the rest and `hospital/test_foss.py` checks every page.
- People can take their data with them. When you store something new about a person, add it to
  `download_my_data_view`.
- Don't tie iCare to one company's service: use open standards such as SMTP.
- If a change affects what is stored or who can see it, update
  [PRIVACY_POLICY.md](/PRIVACY_POLICY.md).

---

## Architecture

### Accounts and roles

Every user is a Django `User` in one of three groups: `ADMIN`, `DOCTOR` or `PATIENT`. The sign-up
views create the group the first time it is needed. In `hospital/views.py`, `is_admin`, `is_doctor`
and `is_patient` test the group and pages use them like this:

```python
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_dashboard_view(request):
```

After login, `afterlogin_view` sends each user to their dashboard. Doctors and patients whose
`status` is still `False` see a "wait for approval" page instead. Doctor and patient pages check this too,
with `is_approved_doctor` and `is_approved_patient`.

The first admin is made with `python manage.py createsuperuser`; superusers count as hospital admins.
Admins can add more admins at `/adminsignup`, but those cannot open Django's own admin site at
`/admin/`, which is only for superusers.

Invoices (`/download-pdf/<patient id>`) open only for admins and the patient they belong to.

### Environment settings

`iCare/env.py` reads `ICARE_DEBUG`, `ICARE_SECRET_KEY` and `ICARE_ALLOWED_HOSTS` from the environment first, then
from the git-ignored `.env` file; `.env.example` describes them. If there is no key and debug is on, it adds a random
one to `.env`. Changing the key logs everyone out but does not affect passwords or data. Restart the website after
editing `.env`; with Docker, run `docker compose up` again.

`compose.yaml` runs the development server in Docker with the project folder mounted, so the database, uploads and
`.env` are the same files you use without Docker. After changing `requirement.txt`, run `docker compose up --build`.
GitHub needs no key: CI makes a new one. If a workflow ever deploys the website, store the live key as a GitHub Actions
secret, never in a file.

### Data model

| Model                     | What it holds                                                               |
| ------------------------- | --------------------------------------------------------------------------- |
| `Doctor`                  | Profile of a doctor, linked to a `User`; `status` means approved            |
| `Patient`                 | Profile of a patient, linked to a `User`; `status` means approved           |
| `Appointment`             | Request or booking between a patient and a doctor; `status` means approved  |
| `PatientDischargeDetails` | Copy of the patient's details and charges at discharge, used for the invoice |

Things that are easy to get wrong:

- `Patient.assignedDoctorId`, `Appointment.patientId` and `Appointment.doctorId` hold **`User`** ids,
  but `PatientDischargeDetails.patientId` holds the **`Patient`** id.
- They are plain numbers, not foreign keys, so deleting a patient or doctor leaves their
  appointments and discharge records behind.
- `Appointment.appointmentDate` is the day it was booked; `startsAt` is when it takes place and is empty for
  appointments from before v1.0.0.
  `Patient.admitDate` is set when the patient is created and again on approval; the invoice counts days from it.
- Discharge records hold only the doctor's first name. Use `discharges_of` to list them for a doctor, because it
  also checks who the patient is assigned to.
- Pages that change something must use `@require_POST` and `post_button.html`, never a plain link.

### Profile pictures

Uploads land in `media/profile_pic/`, which Git ignores. `picture_view` serves them after checking who is asking.
Templates show them with `{{ doctor.picture_url }}`, which falls back to a drawing. Copies of iCare from before v1.0.0
kept them in `static/profile_pic/`: move that folder to `media/`.

### Money, appointment times and exchange

- Show amounts with `{{ amount|money:currency }}` (`{% load money %}`), using the invoice's own `currency`, never the
  website's current one.
- Check `Appointment.is_taken` before approving or moving an appointment. `AppointmentTimeMixin` does it for forms.
- `reminders.py` must never put an appointment's description in an email.
- `fhir.py` and `hl7v2.py` turn files into the plain records in `exchange.py` and only `exchange.add` stores them. To
  support another format, write a module like those two and call it in `exchange.read`.
- Exported records are identified by `SiteSettings.site_id` and imported ones keep their original identifier in `externalId`.
- To check a changed FHIR export with an independent library, install
  [fhir.resources](https://pypi.org/project/fhir.resources/) (BSD) in a separate environment and load the file with its
  `R4B` `Bundle` class.

### Settings, backup and updates

- `documents.py` turns `CHANGELOG.md` and `PRIVACY_POLICY.md` into pages without links. The newest `# [vX.Y.Z](...)`
  heading in `CHANGELOG.md` is also the version iCare shows and compares with GitHub, so update it for every release.
- `backup.py` checks a file completely before changing anything. Add new models to `MODELS` there and raise `FORMAT` if
  older versions could not read the result.
- `updates.py` moves a Git copy to the release's tag, fast-forward only. `SELF_UPDATE` in `iCare/settings.py` removes the
  section, addresses and command for application stores.
- Backup, import and updates are for superusers only (`owner_only`), because they reach every account and the server.
- `static/js/theme.js` sets Bootstrap's `data-bs-theme`; `static/css/theme.css` adjusts iCare's own colours. Look at new
  pages in both themes.

### Invoices

`discharge_patient_view` works out the bill: room charge × days spent, plus doctor fee, medicine
and other charges. `download_pdf_view` renders `download_bill.html` and xhtml2pdf turns it into a
PDF. xhtml2pdf supports only [some CSS](https://xhtml2pdf.readthedocs.io/), so check the PDF itself
after changing that template.

---

## Useful commands for developers

The npm scripts use `.venv` if it exists, so there is no need to activate it for them.

| Command                                   | What it does                                           |
| ----------------------------------------- | ------------------------------------------------------ |
| `npm start`                               | Run the website at http://127.0.0.1:8000/              |
| `npm test`                                | Run the tests                                          |
| `npm run lint` / `npm run lint:fix`       | Ruff: report problems / fix what can be fixed          |
| `npm run format` / `npm run format:check` | Prettier: format the config files / only check         |
| `npm run check`                           | Django's own checks and no missing migrations          |
| `npm run licenses`                        | FOSS licence check for the installed Python packages   |
| `npm run verify`                          | All of the checks above and the tests                  |
| `python manage.py makemigrations`         | Create a migration after changing `hospital/models.py` |
| `python manage.py migrate`                | Apply migrations to `db.sqlite3`                       |
| `python manage.py createsuperuser`        | Create the first admin                                 |
| `reuse lint`                              | Check that every file states its copyright and licence |

`.vscode/launch.json` has the same run, test and migrate actions for VS Code's **Run and Debug** view.
Choose `.venv` as the Python interpreter first.

---

## Git hooks

`npm install` sets up two [husky](https://typicode.github.io/husky/) hooks:

- **Pre-commit** (`.husky/pre-commit`) runs Ruff and Prettier on the staged files, adds their fixes to
  the commit, then checks that the models and migrations agree.
- **Pre-push** (`.husky/pre-push`) runs `npm run verify` on the whole project.

In an emergency, skip them with `--no-verify`; CI still runs the checks.

---

## Using a different GitHub account from VS Code

The GitHub CLI (`gh`) and VS Code store their logins separately, so `gh` and Git can use one account while VS Code
stays signed in to another.

1. In your browser, sign in to GitHub as the account that has access to this repository. Then log in with `gh` and make
   Git use that login:

   ```bash
   gh auth login --hostname github.com --git-protocol https --web
   gh auth setup-git
   ```

2. Check the account. The remote should start with `https://github.com/`; with `git@github.com:`, your SSH key decides
   the account instead.

   ```bash
   gh auth status
   git remote -v
   ```

3. Set the commit author for this repository only, because logging in does not change it:

   ```bash
   git config user.name "Your Name"
   git config user.email "you@example.com"
   ```

If Git still uses the wrong account:

- **VS Code supplies a separate login:** add these to your VS Code _user_ settings (not `.vscode/`) and open a new
  terminal. Extensions stay signed in.

  ```json
  "github.gitAuthentication": false,
  "git.terminalAuthentication": false
  ```

- **A token overrides `gh`:** if `gh auth status` mentions `GH_TOKEN` or `GITHUB_TOKEN`, run
  `unset GH_TOKEN GITHUB_TOKEN` and remove it from your shell's startup file.
- **`gh` has several accounts:** choose one with `gh auth switch --user USERNAME`.

---

## Upgrading dependencies

Dependabot opens a pull request when a package has a new version. To upgrade by hand:

```bash
# See what is out of date
.venv/bin/pip list --outdated
npm outdated

# Edit the versions in requirement.txt / requirement-dev.txt, then
.venv/bin/pip install -r requirement-dev.txt
npm install --save-dev --save-exact husky@latest lint-staged@latest prettier@latest

npm run verify
```

For a new Django version, read its [release notes](https://docs.djangoproject.com/en/stable/releases/)
first and run the tests with `.venv/bin/python -Wa manage.py test` to see deprecation warnings.

`DEFAULT_AUTO_FIELD` in `iCare/settings.py` keeps the integer primary keys the existing migrations
created. Django 6 uses bigger ones by default, so removing it needs a migration.

Dependabot does not cover the libraries in `static/vendor/`. To upgrade one, download it with
`npm pack bootstrap@latest` or `npm pack @fortawesome/fontawesome-free@6`, copy the same files over the old ones, run
the tests and look at the pages in a browser. Every page gets them from
[`templates/hospital/bootstrap.html`](/templates/hospital/bootstrap.html). Icon names come from versions 4 and 6 of
Font Awesome; `v4-shims.min.css` makes the old ones work.

---

## Fastlane metadata

`fastlane/metadata/android/en-GB/` holds a store-style title, descriptions, changelogs and images in
the format F-Droid and Fastlane read. iCare is a website and has no Android application, so no store uses
this yet. Keep it in step with the README so it is ready if an application is made. The short description must
stay within 80 characters.

---

## Updating version notes

For each release:

1. Add a section to the top of [CHANGELOG.md](/CHANGELOG.md). Its heading must contain the tag in
   square brackets, e.g. `# [v1.1.0](https://github.com/ASPTechInc/iCare/tree/v1.1.0)`, because the
   release workflow uses it to find the release notes.
2. Change `version` in `package.json`.
3. Add a short version of the notes in `fastlane/metadata/android/en-GB/changelogs/`.

---

## Releasing the application

Merge everything into `main`, then push a version tag:

```bash
git checkout main && git pull
git tag v1.0.0
git push origin v1.0.0
```

`.github/workflows/release.yml` runs the tests and creates a GitHub release with the notes from
CHANGELOG.md. GitHub adds the source code archives.

---

## Testing GitHub workflows locally

[**`act`**](https://github.com/nektos/act) runs your `.github/workflows/` files locally inside
Docker containers, without pushing to GitHub or using Actions minutes.

### Installation

- **macOS (Homebrew)**
  ```bash
  brew install act
  ```
- **Linux**
  ```bash
  curl -s https://raw.githubusercontent.com/nektos/act/master/install.sh | sudo bash
  ```
- **Windows (Chocolatey / Scoop)**
  ```bash
  choco install act
  # or
  scoop install act
  ```

### Add to path

```bash
echo 'export PATH="$HOME/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

### Create hidden files

Create these files in the project root directory.

.secrets

```bash
# Contents of .secrets
GITHUB_TOKEN=<github-personal-access-token>
```

### Add your user to the docker group

```bash
# Add your user to the docker group
sudo usermod -aG docker $USER

# Install 'newgrp' command
sudo apt install util-linux-extra

# Apply the group changes
newgrp docker

# Verify the fix
docker ps
```

> If changes do not take effect, log out and log back in

### Common commands

> Alternatively, the `act` command can be executed as `~/bin/act`

```bash
# List all jobs in the workspace
act -l

# Run the CI tests as for a pull request
act pull_request -j test -W .github/workflows/ci.yml

# Run the FOSS audit
act pull_request -W .github/workflows/foss_audit.yml

# Dry run of the release workflow (shows steps without executing them)
act push --secret-file .secrets -n -W .github/workflows/release.yml

# If you get "DNS error" or "Name resolution failure", try host networking:
# act pull_request -j test -W .github/workflows/ci.yml --network host
```

> [!NOTE]
> Given that `act` uses Docker containers to run workflows, you will need **Docker** (or an
> alternative like Podman) installed and running.

---

## Stop tracking files in Git

The command, `git rm -r --cached <name-of-file-or-directory>` will remove the specified file or
folder from Git's index (the staging area) without deleting the actual files from your computer.

> The commands must be executed in the project root directory

```bash
# e.g. stop tracking a database that was committed by mistake
# (it is listed in .gitignore because it holds personal data)

git rm --cached db.sqlite3

# Commit the change
git commit -m "Stop tracking the database"
```

> The file stays in the Git history. If it held real personal data, remove it from the history too.

---

## Convert MP4 to GIF

### Install ffmpeg & gifsicle

- Linux (Ubuntu/Debian): `sudo apt update && sudo apt install ffmpeg gifsicle`
- macOS: `brew install ffmpeg gifsicle`
- Windows: Install via `winget install ffmpeg` or download from [ffmpeg.org](https://ffmpeg.org/).

```bash

ffmpeg -i input.mp4 -vf "fps=15,scale=720:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse" output.gif

# Lossy compression
gifsicle -O3 --lossy=80 output.gif -o optimised.gif
```

### Insert GIF in README.md

```html
<p align="center">
  <img src="optimised.gif" width="600" alt="Application demo" />
</p>
```
