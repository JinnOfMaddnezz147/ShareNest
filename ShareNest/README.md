# ShareNest – Community-Based Item Sharing and Borrowing Platform

A working student-project model built with **Python Django 5 · SQLite · Bootstrap 5 (HTML/CSS)**.
Payments are **simulated** – no real money is moved and no card details are stored.

## 1. Run it (3 commands)

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo --reset      # fills the database with demo data
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. A ready-made `db.sqlite3` (demo data) and the sample item photos in `media/` are included, so everything works immediately. Anything you add or change is saved in that same database next to the demo data; `migrate` and `seed_demo` never delete it (`seed_demo --reset` is the only command that wipes it). Bootstrap is bundled in `static/vendor`, so it runs **offline**.

Run the automated tests: `python manage.py test core`

To reload the demo data into a fresh/empty database: `python manage.py loaddata core/demo_data.json` (photos come from `media/`).

Forgot-password emails are printed in the terminal running `runserver` (console email backend, demo only).

## 2. Demo logins (password for all: `demo1234`)

| Role | Username | Notes |
|---|---|---|
| Administrator | `admin` | Admin panel at `/admin-panel/` |
| Community Manager | `anita` | Manages *Lakeview Residency* (has a pending join request) |
| Community Manager | `joseph`, `arun` | Manage *St. Thomas College Campus* / *Kakkanad Neighbourhood Circle* |
| Registered users | `rahul`, `meera`, `priya` | Each is both lender and borrower |

A manager is also an ordinary user (can lend/borrow). Django's own admin is at `/django-admin/` (same `admin` login).

## 3. Modules → where they live

| # | Module (from the abstract) | App / key files |
|---|---|---|
| 1 | Registration & Authentication | `accounts/` (views, forms) |
| 2 | User Profile | `accounts/models.py` (`Profile`), profile pages |
| 3 | Community Management | `communities/` + manager pages in `dashboard/` |
| 4 | Item Management | `items/` (`Item`, `Category`) |
| 5 | Item Browsing & Search | `items/views.py → browse` (keyword, category, community, free/paid, date availability) |
| 6 | Borrowing & Booking Management | `bookings/` (`BorrowRequest`) |
| 7 | Payment & Transaction (simulated, 10 % commission) | `bookings/services.py`, `Transaction` |
| 8 | Availability & Return Management | `Item.is_free_for`, `bookings/services.py`, history page |
| 9 | Ratings, Reviews & Complaints | `feedback/` |
| 10 | Admin | `dashboard/` (`/admin-panel/`) |

## 4. How a borrowing works

```
Pending ──owner accepts──▶ Approved ──borrower pays (simulated)──▶ Paid ──owner hands over──▶ Borrowed
   │                          │  (free items skip payment)                                       │
   └─▶ Rejected               └─▶ Cancelled                          borrower marks returned ◀───┘
                                                                              │
                          Completed ◀── owner checks condition ◀── Returned (awaiting owner check)
```

Money rules (all in `bookings/services.py`):

* Fee = `fee per day × number of days`; deposit = the item's refundable deposit.
* Borrower pays **fee + deposit** at once (simulated).
* On a confirmed return: **10 % commission on the fee only** goes to the platform, the rest is paid out to the owner.
* Deposit is **refunded** if the item came back in good condition, or **given to the owner** if damaged.
* Cancelling after payment refunds everything. Free items never create payments or commission.
* Dates that overlap an *approved/paid/borrowed* booking are blocked (the item page shows booked dates).

Other rules I assumed (easy to change): commission rate is `COMMISSION_RATE` in `sharenest/settings.py`;
the administrator creates communities and assigns their manager; a user sees an item only if they are an approved
member of a community the owner shared it in; max booking length is 60 days.

## 5. Database (ER summary)

* `User` 1—1 `Profile`
* `Community` (manager → User) ⟷ `Membership` (user, community, status) ⟷ `User`
* `Category` 1—n `Item` (owner → User, M2M → `Community`)
* `Item` 1—n `BorrowRequest` (borrower → User, status, fee/deposit/commission snapshot)
* `BorrowRequest` 1—n `Transaction` (payment / commission / payout / deposit refund / deposit forfeit)
* `BorrowRequest` 1—n `Review` (reviewer, reviewee, rating 1-5)
* `Complaint` (complainant, against_user?, item?, request?, community?, status, admin_response)

## 6. Project layout

```
sharenest/        settings, root urls
core/             home page, shared helpers, demo-data command (management/commands/seed_demo.py), tests
accounts/ communities/ items/ bookings/ feedback/ dashboard/
templates/        Bootstrap templates (base.html + one folder per app)
static/           css/sharenest.css, vendor/ (Bootstrap 5.3 + Icons, bundled)
media/            uploaded / generated item images
```
