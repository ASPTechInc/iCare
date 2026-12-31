# Contributing to iCare

Thanks for your interest in contributing to **iCare**!
iCare is a free and open source (FOSS) hospital management website and your contributions help make
it better for everyone.

---

## How to contribute

1. **Fork the repository** to your GitHub account.
2. **Clone your fork** to your local machine.
3. **Install dependencies** (Python 3.12 or newer and Node.js 22.22.1 or newer for the git hooks):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate    # Windows: .venv\Scripts\activate
   pip install -r requirement-dev.txt
   npm install
   ```

4. **Create a new branch** for your work:

   ```bash
   git checkout -b feature/your-feature-name
   ```

5. **Make your changes**. Follow the project's code style and structure (see below).
6. **Run the checks** to make sure nothing is broken (see [Checks](#checks)).
7. **Commit your changes** with clear and descriptive messages.
8. **Push to your fork**:

   ```bash
   git push origin feature/your-feature-name
   ```

9. **Create a pull request** from your fork's branch to the `main` branch of the original
   repository.

---

## Good first issues

New to the project? Issues labelled
[`good first issue`](https://github.com/ASPTechInc/iCare/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
are small, well-defined tasks that don't need deep knowledge of the codebase. Comment on one to say
you're working on it so nobody duplicates the effort and ask questions in the issue if anything is
unclear.

Maintainers: when filing a good first issue, include which file(s) to look at, what "done" looks
like and how to test it.

---

## Technical stack

- **Language**: [Python](https://www.python.org/) 3.12 or newer
- **Framework**: [Django](https://www.djangoproject.com/)
- **Database**: SQLite (`db.sqlite3`, created by `python manage.py migrate`)
- **Pages**: Django templates with [Bootstrap](https://getbootstrap.com/) and
  [django-widget-tweaks](https://github.com/jazzband/django-widget-tweaks) for form fields
- **PDF invoices**: [xhtml2pdf](https://github.com/xhtml2pdf/xhtml2pdf)

See the [project structure in the README](README.md#project-structure) and the
[developer notes](docs/DEVELOPER_NOTES.md) for how the code is organised.

---

## Code style

- **Python**: [Ruff](https://docs.astral.sh/ruff/) reports errors such as unused imports and
  undefined names. Follow [PEP 8](https://peps.python.org/pep-0008/) in new code.
- **Config files**: Prettier formats YAML, JSON and JavaScript; don't format them by hand. Markdown
  is wrapped by hand at about 100 characters.
- **Permissions**: Every page that shows or changes a user's data needs `@login_required` and a role
  check such as `@user_passes_test(is_admin)`. Also check that the record belongs to the user.
- **Database changes**: Run `python manage.py makemigrations` after changing `hospital/models.py` and
  commit the migration. Never edit a migration that has already been released.
- **Forms**: Every form that posts needs `{% csrf_token %}`.
- **Accessibility**: Give images `alt` text and form fields a label and make sure pages work with
  the keyboard and on a phone-sized screen.
- **FOSS and privacy**: Do not add analytics, ads or any closed-source dependency. See
  [FOSS and privacy principles](docs/DEVELOPER_NOTES.md#foss-and-privacy-principles).
- **Keep PRs focused**: Small, single-purpose changes are easier to review and safer to merge.

---

## Checks

Before opening a pull request, run:

```bash
# Formatting, lint, models and migrations, package licences and the tests
npm run verify

# Or one at a time:
npm run format:check   # Prettier (fix with: npm run format)
npm run lint           # Ruff (fix what it can with: npm run lint:fix)
npm run check          # Django's own checks and no missing migrations
npm run licenses       # Every Python package has a FOSS licence
npm test               # Django tests
```

Then try your change in a browser as each kind of user it affects.

`npm install` also sets up git hooks that run these checks when you commit and push. See
[Git hooks](docs/DEVELOPER_NOTES.md#git-hooks) in the developer notes.

### Tests

The tests are in [`hospital/tests.py`](hospital/tests.py) and use Django's test runner with a
temporary database, so they never touch your data.

```bash
# One class or one test
python manage.py test hospital.tests.AdminTests

# Coverage
coverage run manage.py test && coverage report
```

Add or update tests when you change what a page does, especially who can open it, approvals and
the invoice total. Use made-up people in tests.

---

## Reporting issues

If you find a bug or have a feature request, please
[open an issue](https://github.com/ASPTechInc/iCare/issues) and include:

- a clear title and description
- steps to reproduce (for bugs)
- expected vs actual behaviour
- screenshots, recordings or logs if helpful
- your browser, Python version and whether you were logged in as an admin, doctor or patient

Please don't post real patient or doctor details. Report security problems privately, as described
in [SECURITY.md](SECURITY.md).

---

## Pull request checklist

Before submitting your PR, please ensure:

- [ ] `npm run verify` passes and new behaviour has tests.
- [ ] Model changes include a migration.
- [ ] New pages check the user's login and role.
- [ ] No tracking or proprietary dependency was added.
- [ ] You tested the change in a browser.
- [ ] Your PR description clearly explains the change.
- [ ] You kept the scope focused and avoided unrelated edits.

---

## Questions or help

If you have questions or need help setting up the environment, please
[open an issue](https://github.com/ASPTechInc/iCare/issues).
