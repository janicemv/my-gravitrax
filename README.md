# My GraviTrax

A Django app built from GraviSheet 12.03 (Masked Marble): what each set contains, the sets you own and the tracks you can build with them.

## Run it on your computer

```sh
./start.sh
```

The script uses this folder's `.venv` if there is one (and creates it otherwise), installs what is missing, prepares the database and starts the app. There is no need to activate the `.venv` first. Stop it with Ctrl+C. Run it again after every code update.

Open http://localhost:8000 and create your account. To copy the sets already marked in the spreadsheet to it, run this in another terminal:

```sh
.venv/bin/python manage.py load_catalog --owner you@example.com
```

In this mode emails, such as password resets, show up in the terminal.

### Open it on a phone on the same network

Add your computer's IP address to `.env`, for example `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.0.10`. Run `./start.sh 0.0.0.0:8000` and open `http://192.168.0.10:8000` on the phone. Only do this on a network you trust, because there is no https here.

### Admin

```sh
.venv/bin/python manage.py createsuperuser
```

Then open http://localhost:8000/goddess/ and sign in with your email or username. The address is set in `config/urls.py`.

## Update the data

Download the spreadsheet as .xlsx and run:

```sh
.venv/bin/python manage.py import_gravisheet "path/to/spreadsheet.xlsx"
```

Everyone's quantities are kept. If the spreadsheet comes without track names and codes, the command keeps the current tracks and says so. That happens when Google Sheets isn't allowed to bring in the data from the source spreadsheet: open the "Tracks to Build" tab, click "Allow access" on the cell with `#REF!` and download it again.

## Languages

The code and its texts are in English. The app is also shown in Portuguese, Dutch and French, translated in `locale/`. After changing a text, update the translations (this needs `gettext`; on a Mac, `brew install gettext`):

```sh
.venv/bin/python manage.py makemessages -l pt_BR -l nl -l fr --no-location --ignore=.venv
# edit locale/*/LC_MESSAGES/django.po
.venv/bin/python manage.py compilemessages --ignore=.venv
```

Names of sets, pieces and tracks, and the notes, stay as they are in the spreadsheet.

## How the filter works

A track can be built when, for every piece, the quantity it needs is at most the total in the account's sets. Marbles of any color count together. This is the same formula the spreadsheet uses.

## Deploy on Railway

The `Dockerfile` does everything: it installs the app, prepares the static files, creates the tables, loads the catalog and starts the server. Don't use `railway.json`: Railway stops reading it on 2027-01-01.

In the app's service, under **Variables**:

| Variable | Value |
| --- | --- |
| `SECRET_KEY` | generate one with `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (use the name of your database service) |
| `RESEND_API_KEY` | a key created at resend.com |
| `DEFAULT_FROM_EMAIL` | an address on the domain verified at Resend |
| `ALLOW_SIGNUP` | `False` once you have your account, if nobody else will use it |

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

## Credits

The sets, pieces, tracks and formulas come from [GraviSheet](https://www.marbletrax.com/), by [Chris (Masked Marble)](https://www.patreon.com/cw/MaskedMarble). Each track also names the person who shared it.
