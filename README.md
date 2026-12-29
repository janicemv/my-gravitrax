# My GraviTrax

**Everything here comes from [GraviSheet](https://www.marbletrax.com/), by Chris (Masked Marble).** The sets, pieces, tracks, photos and formulas are the work of Chris and of the people who shared their tracks; each track names its contributor when the spreadsheet does. If you find this useful, support Chris on [Patreon](https://www.patreon.com/cw/MaskedMarble).

**[Open the GraviSheet spreadsheet](https://docs.google.com/spreadsheets/d/1T-hLIBz05q4QMlt7xQ63Y1SrnG_3HYWchF_nLXvYkJg/template/preview)** in Google Sheets to see the original or make your own copy (needs a Google account).

This is an unofficial fan project, not affiliated with or endorsed by Ravensburger, the maker of GraviTrax.

## Try it

Open the [live app](https://my-gravitrax-production.up.railway.app/) and sign in with the shared guest account:

- **Username:** `gravi_guest`
- **Password:** `LetTheMarblesRoll`

The first page explains the project and has a button that signs you in as the guest. Everyone uses the same guest account, so its sets and favorites can change at any time. Please don't add personal information. The app locks this account's password, email and two-step verification, so it keeps working for everyone.

## What it does

My GraviTrax turns the GraviSheet 12.03 spreadsheet into a web app that works on phones and computers. Tell it which GraviTrax sets you own and it shows which tracks you can build.

- **Contents:** see the pieces that come in each of 95 sets.
- **My sets:** save how many of each set you own, and see your total pieces and cost.
- **Tracks:** browse 501 tracks, search them, and show only the ones you can build with your sets. Each track page lists the pieces you are missing.
- **Filter by piece:** pick pieces, such as a cannon and a loop, and see only the tracks that use all of them.
- **Track codes and videos:** copy a track's code or open it in the GraviTrax app, and watch its video when there is one.
- **Favorites:** keep the tracks you like in one list.
- **Accounts:** each person has their own sets and favorites, with optional two-step verification.
- **Languages:** English, Portuguese, Dutch and French.

### How the "can build" filter works

A track can be built when, for every piece, the quantity it needs is at most the total in the account's sets. Marbles of any color count together. This is the same formula the spreadsheet uses.

## Stack

- Python 3.11 or newer and Django 5.2
- django-allauth for accounts and two-step verification
- Django templates with plain CSS and JavaScript, with no build step
- SQLite on your computer, Postgres in production
- Docker, Gunicorn and WhiteNoise for deployment

## Install

You need Git and Python 3.11 or newer.

### macOS and Linux

```sh
git clone https://github.com/janicemv/my-gravitrax.git
cd my-gravitrax
./start.sh
```

The script creates a `.venv` and a `.env` with a new secret key if they don't exist, installs the packages, prepares the database, loads the catalog and starts the app. Stop it with Ctrl+C. Run it again after every code update.

### Windows

In PowerShell:

```powershell
git clone https://github.com/janicemv/my-gravitrax.git
cd my-gravitrax
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -c "import secrets; open('.env', 'w').write('DEBUG=True\nSECRET_KEY=' + secrets.token_urlsafe(50) + '\n')"
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py load_catalog
.venv\Scripts\python manage.py runserver
```

Next time, only the last command is needed. The other commands in this README are written for macOS and Linux: on Windows, use `.venv\Scripts\python` instead of `.venv/bin/python`.

### First steps

Open http://localhost:8000, create your account and mark your sets under **My sets**. In this mode emails, such as password resets, show up in the terminal.

### Open it on a phone on the same network

Add your computer's IP address to `.env`, for example `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.0.10`. Run `./start.sh 0.0.0.0:8000` and open `http://192.168.0.10:8000` on the phone. Only do this on a network you trust, because there is no https here.

### Admin

```sh
.venv/bin/python manage.py createsuperuser
```

Then open http://localhost:8000/admin/ and sign in with your email or username. The address is set in `config/urls.py`.

### Guest account log

What is done with the shared guest account (`gravi_guest`, or the username in `GUEST_USERNAME`) is logged: sign-ins, sign-outs, pages opened and changes made. See it in the admin, in **Site activity**, under **Guest activity**. Each sign-in gets a random visit code, so visits can be told apart without storing IP addresses. Passwords, emails and search terms are not stored in this log. Rows older than 90 days are deleted at the next guest sign-in. Other accounts are not logged.

### Page views

The app counts how many times each page is opened per day. See it in the admin, in **Site activity**, under **Page views**, with the total for the days and pages you filter. Only the day, the page and the number are stored: no cookies, IP addresses, accounts or outside services. Visits by admin accounts and by known bots are not counted, and neither are the admin and the account settings pages. One person opening a page twice counts as two views. Days follow the `TIME_ZONE` variable, which is UTC by default.

### Popular tracks

Views, favorites and opens of each track, in the admin, in **Site activity**, under **Popular tracks**. Click a column to sort by it, and filter by the last 7 or 30 days. Views come from the page views above, and opens are taps on "Open in the app". Favorites are the current number, whatever the period.

### Searches without results

Texts searched in tracks, sets and pieces that match nothing in the catalog, with how many times and when they were last searched. See them in the admin, in **Site activity**, under **Searches without results**. Who searched is not stored. Rows are deleted 90 days after the last search.

### Site errors

Errors that break a page, in the admin, in **Site activity**, under **Site errors**: what happened, on which page, in which line of code and how many times. The same error in the same line is one row. IP addresses, accounts, form values and search terms are not stored, and error messages are only kept for the catalog pages. Rows are deleted 90 days after the last time. If the database itself is down, the error is only in the server's log.

## Update the data

Make a copy of [GraviSheet](https://docs.google.com/spreadsheets/d/1T-hLIBz05q4QMlt7xQ63Y1SrnG_3HYWchF_nLXvYkJg/template/preview), download it as .xlsx and run:

```sh
.venv/bin/python manage.py import_gravisheet "path/to/spreadsheet.xlsx"
```

Everyone's quantities are kept. If the spreadsheet comes without track names and codes, the command keeps the current tracks and says so. That happens when Google Sheets isn't allowed to bring in the data from the source spreadsheet: open the "Tracks to Build" tab, click "Allow access" on the cell with `#REF!` and download it again.

To copy the sets marked in the spreadsheet's "Sets You Own" tab to your account, run `.venv/bin/python manage.py load_catalog --owner you@example.com`.

## Languages

The code and its texts are in English. The app is also shown in Portuguese, Dutch and French, translated in `locale/`. After changing a text, update the translations (this needs `gettext`; on a Mac, `brew install gettext`):

```sh
.venv/bin/python manage.py makemessages -l pt_BR -l nl -l fr --no-location --ignore=.venv
# edit locale/*/LC_MESSAGES/django.po
.venv/bin/python manage.py compilemessages --ignore=.venv
```

Names of sets, pieces and tracks, and the notes, stay as they are in the spreadsheet.

## Deploy on Railway

The `Dockerfile` does everything: it installs the app, prepares the static files, creates the tables, loads the catalog and starts the server. Don't use `railway.json`: Railway stops reading it on 2027-01-01.

In the app's service, under **Variables**:

| Variable | Value |
| --- | --- |
| `SECRET_KEY` | generate one with `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (use the name of your database service) |
| `RESEND_API_KEY` | a key created at resend.com |
| `DEFAULT_FROM_EMAIL` | an address on the domain verified at Resend |
| `ALLOW_SIGNUP` | `False` once you have your account, if nobody else will use it. The about page then says that new accounts can't be created |
| `GUEST_USERNAME`, `GUEST_PASSWORD` | the shared account that the about page offers to visitors, once you have created it. Its password is shown to everyone. Leave the password empty to hide it |

The Railway domain, https and visitor IP addresses are set up automatically. For an extra domain of your own, use `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

Under **Settings**: generate the domain in Networking and set the Healthcheck Path to `/health/`.

Without `RESEND_API_KEY` (or `EMAIL_URL`), new accounts aren't asked to confirm their email and can sign in right away. Password reset links only show up in the service's logs. They give access to the account, so don't share them.

Once email is set up, confirmation comes back by itself. People who signed up earlier have to confirm their address the next time they sign in.

Each deploy reloads sets, pieces and tracks from `catalog.json`. Accounts and quantities are kept, but changes made to the catalog in the admin are undone.

The same `Dockerfile` works on other servers. See `.env.example` for the variables.

## Tests

```sh
.venv/bin/python manage.py test
```

Code style is checked with [Ruff](https://docs.astral.sh/ruff/):

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/ruff check --fix .
.venv/bin/ruff format .
```

GitHub runs the tests and these checks on every pull request and on every push to `main`.
