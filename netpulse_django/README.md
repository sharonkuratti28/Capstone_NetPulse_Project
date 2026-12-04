# NetPulse Django

An independent Django implementation of the NetPulse device-monitoring scenario. It uses its own SQLite database in this folder and does not import the FastAPI project or its database.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`.

## Run and Admin

Create your own administrator interactively, then start the server:

```bash
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8085
```

Open the dashboard at <http://127.0.0.1:8085/>, inventory at <http://127.0.0.1:8085/devices/>, and Admin at <http://127.0.0.1:8085/admin/>. Admin provides device CRUD, search by ID/name/IP and filters by type/status. The dashboard's Add device action opens the Admin creation form.

## Model and Migrations

`Device` has a unique device ID, name, Router/Switch/Server type, IP address, Online/Offline status (default Online), location and creation timestamp. The model is the Django ORM representation; migrations version schema changes. `makemigrations` creates migration files and `migrate` applies them to this project's `db.sqlite3`.

## Dashboard and MTV

The overview derives total, online, offline and distinct-location counts from ORM queries. Inventory search matches name, ID, IP or location, and type/status GET filters can be combined without changing records.

MTV request flow: browser -> URL route -> view -> model/ORM -> SQLite -> template -> browser. The view handles a request, asks the model/ORM for data, then renders a template; the template presents the response.

## Seed data and ORM examples

Run `python manage.py seed_devices` any time. It adds 15 predefined devices (5 of each type, 11 online, 4 offline) with `get_or_create`; it never overwrites or deletes existing records. A second run creates zero duplicates. On a fresh database the expected overview is 15 total, 11 online, 4 offline and 5 locations; added learner records remain and are included in actual totals.

Try these read-only ORM examples in `python manage.py shell`:

```python
from devices.models import Device
Device.objects.all()
Device.objects.count()
Device.objects.filter(status="Online")
Device.objects.filter(device_type="Router")
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="server")
```

`all()` maps to a row selection, `count()` to a database count, exact `filter()` calls to equality predicates, and `icontains` to a case-insensitive substring match. QuerySets are lazy until evaluated.

## Evidence checklist

- Admin Devices page showing list, Add, search and filters.
- Dashboard showing 15 / 11 / 4 / 5 on a fresh seeded database.
- Inventory search and type/status filter results, plus the Admin Add device form.
- First and second `seed_devices` outputs and passing `python manage.py test` results.
- Screenshot saved at `../images/netpulse-django-submission.png`.