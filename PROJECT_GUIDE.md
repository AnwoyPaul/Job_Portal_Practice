# ODDJobBD: the complete project guide (for a beginner)

This one file explains your own project: what is where, how the parts talk to each other, and how to
build something like it yourself. All code under "From your project" was copied from your files by a
script, so it is real. Code under "Practice" is new, for you to type.

**How to use it:** do not read it all at once. Read parts 1–3 today, part 4 (models) next, then one
topic of part 6 a day. After each topic, open the real file and find the same lines.

## Contents

1. [The big picture](#1-the-big-picture)
2. [Run the project](#2-run-the-project)
3. [Project structure](#3-project-structure)
4. [Data models and how they connect](#4-data-models-and-how-they-connect)
5. [Which file connects to which](#5-which-file-connects-to-which)
6. [Learn Django from your own code](#6-learn-django-from-your-own-code)
7. [The main stories, step by step](#7-the-main-stories-step-by-step)
8. [Practice: build a feature yourself](#8-practice-build-a-feature-yourself)
9. [Build your next project without help](#9-build-your-next-project-without-help)
10. [When something breaks](#10-when-something-breaks)
11. [Words and self-test](#11-words-and-self-test)
12. [Appendix: every page and every template](#12-appendix-every-page-and-every-template)

---

## 1. The big picture

ODDJobBD is a website where **workers** post services and **customers** book them. **Staff**, a
**Skill Reviewer** and an **admin** run it.

Built with: Python, **Django** (the web framework), **PostgreSQL** (the database), HTML templates,
CSS, a little JavaScript, AdminLTE (admin panel look) and SSLCommerz (online payment, test money).

### One request, from click to screen

Every page in every Django project works like this. Learn this and the rest is detail.

```text
Browser asks for /jobs/
   |
   v
1. job_portal/urls.py      "jobs/..." -> look in jobs/urls.py
2. jobs/urls.py            "" -> JobListView
3. jobs/views/services.py  JobListView asks the database for services
4. jobs/models.py          Job describes the table; Django writes the SQL
5. jobs/templates/jobs/job_list.html   puts the data into HTML
6. templates/base.html     adds header, footer and the CSS files
   |
   v
Browser shows the page
```

The names for this are **MVT**:

| Letter | Means | Question it answers | In your project |
|---|---|---|---|
| M | Model | What do we save? | `models.py` |
| V | View | What happens when somebody opens this address? | `views.py`, `jobs/views/` |
| T | Template | What does it look like? | `templates/` |

The URL file is the telephone operator that connects an address to a view.

---

## 2. Run the project

```powershell
cd E:\Projects\practice\job_portal
```

```powershell
.\venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

```powershell
python manage.py migrate
```

```powershell
python manage.py setup_roles
```

```powershell
python manage.py createsuperuser
```

```powershell
python manage.py runserver
```

Then open `http://127.0.0.1:8000/`. The admin panel is `/panel/`, Django's own admin is `/admin/`.

| Command | What it does | When |
|---|---|---|
| `venv\Scripts\Activate.ps1` | use this project's own Python packages | every new terminal |
| `pip install -r requirements.txt` | install the packages | first time, or when the list changes |
| `makemigrations` | write down your model changes as a migration file | after editing `models.py` |
| `migrate` | apply migration files to the database | after `makemigrations` or `git pull` |
| `setup_roles` | create or refresh the Staff and Skill Reviewer groups | first time, or when it changes |
| `test` | run all automatic tests | before every commit |

**The `.env` file** holds secrets (database password, payment keys). It is never committed to Git.
`.env.example` lists the names you need: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_NAME`,
`DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `SSLCOMMERZ_STORE_ID`,
`SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_SANDBOX`.

---

## 3. Project structure

A Django **project** is the whole website. An **app** is one folder for one topic.

```text
job_portal/
├── manage.py                 the command tool (runserver, migrate, test)
├── requirements.txt          packages to install
├── .env                      secrets (never commit)
├── CHANGES.md                what was changed and why
│
├── job_portal/               THE PROJECT (settings)
│   ├── settings.py           apps, database, templates, static files
│   └── urls.py               the first URL file: sends each address to an app
│
├── accounts/                 APP: users
│   ├── models.py             CustomUser (with role), Profile
│   ├── views.py              signup, login, my profile
│   ├── forms.py              signup, login and profile forms
│   ├── urls.py               /accounts/...
│   ├── admin.py              users in /admin/, the role -> group rule
│   ├── management/commands/setup_roles.py   who may do what
│   └── templates/accounts/
│
├── jobs/                     APP: the heart of the project
│   ├── models.py             services, bookings, payments, reviews, skill documents
│   ├── views/                one file per topic
│   │   ├── __init__.py       the list of all views
│   │   ├── common.py         small shared helpers
│   │   ├── services.py       browse, details, post, edit, delete
│   │   ├── skills.py         skill documents, private files
│   │   ├── bookings.py       cart, booking, offers, confirm, done
│   │   ├── changes.py        confirmed booking: new time, cancel, "is the work finished?"
│   │   ├── payments.py       online payment, cash, invoice
│   │   └── workers.py        worker profile and dashboard
│   ├── forms.py              forms for services, documents, reviews, address
│   ├── urls.py               /jobs/...
│   ├── migrations/           the history of the database tables
│   ├── templates/jobs/
│   └── test*.py              automatic tests
│
├── core/                     APP: things every page needs
│   ├── models.py             Notification, AuditLog
│   ├── views.py              home page, notifications
│   ├── context_processors.py categories and bell number for every template
│   ├── admin_site.py         the front page of /admin/
│   └── templates/core/
│
├── panel/                    APP: the admin panel at /panel/
│   ├── views.py              all panel pages (no models of its own)
│   ├── forms.py
│   ├── urls.py
│   └── templates/panel/      base.html + one page each + partials/
│
├── chat/                     APP: booking chat and staff chat
│   ├── models.py             ChatMessage
│   ├── views.py              the two chats
│   └── templates/chat/
│
├── booking/  marketplace/  workers/     EMPTY apps (made at the start, not used)
│
├── templates/                templates shared by everybody
│   ├── base.html             header, footer, CSS and JS links
│   ├── partials/             small reusable pieces (job card, form field, icons)
│   └── admin/                small changes to /admin/
│
├── static/                   files sent to the browser as they are
│   ├── css/                  the look
│   ├── js/                   main.js, chat.js, desk.js, panel.js
│   └── assets/               default pictures
│
├── media/                    pictures that users upload (public)
├── private_uploads/          NID and skill files (only a view can give them out)
└── venv/                     Python packages (never commit, never edit)
```

**Tip to say to your supervisor:** the three empty apps are leftovers. The booking and worker features
live in `jobs`.

---

## 4. Data models and how they connect

A **model** is a Python class. Each class is one **table**. Each attribute is one **column**.
Each object is one **row**.

### 4.1 The three kinds of connection

| Kind | Meaning | Example from your project |
|---|---|---|
| `ForeignKey` | many rows point to one row | many `Job`s are posted by one user |
| `OneToOneField` | exactly one for one | one `Profile` for one user |
| `ManyToManyField` | many to many | a `Job` has many `Category`s and the other way round |

`on_delete` says what happens when the row pointed to is deleted:

- `CASCADE`: delete me too (delete a job → its bookings go).
- `SET_NULL`: keep me, empty the link (delete a reviewer → the review stays).

`related_name` is the name for going **backwards**: `user.posted_jobs.all()` gives all jobs of a user.

### 4.2 The map

```text
CustomUser (role: customer / worker / reviewer / admin / staff)
 ├── 1:1  Profile               phone, photo, location, working hours
 ├── 1:1  Userinfo              worker details + NID file
 ├── 1:1  DeliveryAddress       where the work is done
 ├── 1:N  Job                   (posted_by)
 │         ├── N:M  Category
 │         ├── 1:N  PriceOption      "small 200, large 300"
 │         └── 1:N  Application      one customer booking one job
 │                    ├── 1:N  Payment        advance, final; online or cash
 │                    ├── 1:1  BookingReview  stars and comment
 │                    └── 1:N  ChatMessage    booking chat
 ├── 1:N  Application           (applicant: the customer)
 ├── 1:N  SkillDocument         (worker)  ── N:1 Category
 │         └── 1:N  SkillReview      history of the reviewer's decisions
 ├── 1:N  ChatMessage           (member: support chat) and (sender)
 ├── 1:N  Notification          the bell
 └── 1:N  AuditLog              who did what (actor)
```

`1:N` = one to many, `1:1` = one to one, `N:M` = many to many.

The most important table is **Application**: it is one booking. Money, review and chat all hang on it.

### 4.3 Every model and every field

#### CustomUser  (`accounts/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `is_superuser` | BooleanField |  |
| `username` | CharField |  |
| `first_name` | CharField |  |
| `last_name` | CharField |  |
| `email` | EmailField |  |
| `is_staff` | BooleanField |  |
| `is_active` | BooleanField |  |
| `date_joined` | DateTimeField |  |
| `suspension_reason` | TextField |  |
| `role` | CharField |  |

Calculated values and methods: `avatar_url`, `is_verified`, `verified_category_ids`

#### Profile  (`accounts/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |
| `user` | OneToOneField | **CustomUser**, back: `profile`, CASCADE |
| `phone` | CharField |  |
| `avatar` | ImageField |  |
| `lat` | DecimalField |  |
| `lng` | DecimalField |  |
| `area_text` | CharField |  |
| `bio` | TextField |  |
| `languages` | CharField |  |
| `experience_years` | PositiveSmallIntegerField |  |
| `work_days` | CharField |  |
| `work_from` | TimeField |  |
| `work_to` | TimeField |  |

Calculated values and methods: `day_keys`, `work_days_text`

#### Category  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `name` | CharField |  |
| `slug` | SlugField |  |
| `is_active` | BooleanField |  |

#### Job  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `title` | CharField |  |
| `c_name` | CharField |  |
| `description` | TextField |  |
| `image` | ImageField |  |
| `location` | CharField |  |
| `salary` | DecimalField |  |
| `posted_by` | ForeignKey | **CustomUser**, back: `posted_jobs`, CASCADE |
| `date_posted` | DateField |  |
| `review_status` | CharField |  |
| `review_reason` | CharField |  |
| `status` | CharField |  |
| `categories` | ManyToManyField | **Category**, back: `jobs` |

Calculated values and methods: `sync_status`, `application_set_statuses`, `status_key`, `status_label`, `is_verified`, `has_history`, `unproved_categories`, `unticked_categories`

#### PriceOption  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `job` | ForeignKey | **Job**, back: `options`, CASCADE |
| `label` | CharField |  |
| `price` | DecimalField |  |

#### Application  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `job` | ForeignKey | **Job**, CASCADE |
| `applicant` | ForeignKey | **CustomUser**, back: `job_applications`, CASCADE |
| `date_applied` | DateField |  |
| `status` | CharField |  |
| `scheduled_for` | DateTimeField |  |
| `offer_price` | DecimalField |  |
| `counter_price` | DecimalField |  |
| `worker_reply` | CharField |  |
| `option_label` | CharField |  |
| `new_time` | DateTimeField |  |
| `new_time_by` | CharField |  |
| `work_done_at` | DateTimeField |  |
| `cancelled_by` | CharField |  |
| `cancel_reason` | CharField |  |
| `price` | DecimalField |  |

Calculated values and methods: `amount`, `can_finish_alone`, `asks_customer`, `clashes`, `paid_total`, `advance_due`, `advance_paid`, `balance`, `is_paid`, `due_kind`, `due_now`, `cash_waiting`

#### Payment  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `application` | ForeignKey | **Application**, back: `payments`, CASCADE |
| `kind` | CharField |  |
| `method` | CharField |  |
| `tran_id` | CharField |  |
| `amount` | DecimalField |  |
| `status` | CharField |  |
| `val_id` | CharField |  |
| `bank_tran_id` | CharField |  |
| `card_type` | CharField |  |
| `created_at` | DateTimeField |  |
| `paid_at` | DateTimeField |  |

#### BookingReview  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `application` | OneToOneField | **Application**, back: `review`, CASCADE |
| `rating` | PositiveSmallIntegerField |  |
| `comment` | CharField |  |
| `created_at` | DateTimeField |  |

#### Userinfo  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `users` | OneToOneField | **CustomUser**, back: `userdata`, CASCADE |
| `firstn` | CharField |  |
| `lastn` | CharField |  |
| `age` | IntegerField |  |
| `add` | TextField |  |
| `profile_picture` | ImageField |  |
| `nid_document` | FileField |  |

#### SkillDocument  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `worker` | ForeignKey | **CustomUser**, back: `skill_documents`, CASCADE |
| `title` | CharField |  |
| `category` | ForeignKey | **Category**, back: `skill_documents`, SET_NULL |
| `details` | TextField |  |
| `document` | FileField |  |
| `status` | CharField |  |
| `reviewed_by` | ForeignKey | **CustomUser**, back: `reviewed_skill_documents`, SET_NULL |
| `reviewed_at` | DateTimeField |  |
| `reject_reason` | TextField |  |
| `created_at` | DateTimeField |  |

#### SkillReview  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `document` | ForeignKey | **SkillDocument**, back: `reviews`, CASCADE |
| `reviewer` | ForeignKey | **CustomUser**, back: `skill_reviews`, SET_NULL |
| `decision` | CharField |  |
| `file_readable` | BooleanField |  |
| `name_matches` | BooleanField |  |
| `skill_matches` | BooleanField |  |
| `note` | TextField |  |
| `created_at` | DateTimeField |  |

Calculated values and methods: `not_ticked`

#### DeliveryAddress  (`jobs/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `user` | OneToOneField | **CustomUser**, back: `address`, CASCADE |
| `full_name` | CharField |  |
| `phone` | CharField |  |
| `building` | CharField |  |
| `colony` | CharField |  |
| `region` | CharField |  |
| `city` | CharField |  |
| `area` | CharField |  |
| `address` | TextField |  |
| `d_lat` | DecimalField |  |
| `d_lng` | DecimalField |  |

#### Notification  (`core/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |
| `user` | ForeignKey | **CustomUser**, CASCADE |
| `type` | CharField |  |
| `message` | TextField |  |
| `link` | TextField |  |
| `read_at` | DateTimeField |  |

Calculated values and methods: `send`

#### AuditLog  (`core/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |
| `actor` | ForeignKey | **CustomUser**, SET_NULL |
| `action` | TextField |  |
| `entity` | TextField |  |
| `entity_id` | PositiveBigIntegerField |  |
| `details` | TextField |  |

#### ChatMessage  (`chat/models.py`)

| Field | Type | Connects to |
|---|---|---|
| `id` | BigAutoField |  |
| `booking` | ForeignKey | **Application**, back: `chat_messages`, CASCADE |
| `member` | ForeignKey | **CustomUser**, back: `support_messages`, CASCADE |
| `sender` | ForeignKey | **CustomUser**, back: `sent_messages`, SET_NULL |
| `text` | TextField |  |
| `created_at` | DateTimeField |  |


### 4.4 From your project: a model with rules

`ChatMessage` is the smallest complete example. Read it line by line.

*From your project: `chat/models.py`*

```python
class ChatMessage(models.Model):
    """One message. It belongs to ONE of two kinds of chat:
      booking chat  -> "booking" is filled: the customer and the worker of that booking
      support chat  -> "member" is filled: that customer or worker, and our staff"""

    MAX_LENGTH = 1000

    booking = models.ForeignKey('jobs.Application', on_delete=models.CASCADE, null=True, blank=True,
                                related_name='chat_messages')
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                               related_name='support_messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                               related_name='sent_messages')
    text = models.TextField(max_length=MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            # exactly one of the two is filled
            models.CheckConstraint(
                condition=models.Q(booking__isnull=False, member__isnull=True)
                | models.Q(booking__isnull=True, member__isnull=False),
                name='chat_booking_or_member',
            ),
        ]

    def __str__(self):
        return f'{self.sender}: {self.text[:30]}'
```

- `models.Model` → "this class is a table".
- `ForeignKey(..., null=True, blank=True)` → the column may be empty (`null` in the database, `blank` in forms).
- `class Meta: ordering` → rows come back oldest first.
- `CheckConstraint` → the **database itself** refuses a wrong row. Safer than checking only in Python.
- `__str__` → the text shown for a row in the admin.

### 4.5 Calculated values: `@property`

Do not save what you can calculate. "How much is paid?" is worked out from the payments:

*From your project: `jobs/models.py`*

```python
@property
def paid_total(self):
    # .all() (not .filter) so prefetch_related('payments') on a list is used: no extra query per row
    return sum((p.amount for p in self.payments.all() if p.status == 'paid'), Decimal('0'))
```

*From your project: `jobs/models.py`*

```python
# ---- what must the customer pay NOW?
#   booked    -> the 20% advance (if it is not paid yet)
#   completed -> everything that is left
@property
def due_kind(self):
    if self.status == 'booked' and not self.advance_paid:
        return 'advance'
    if self.status == 'completed' and self.balance > 0:
        return 'final'
    return ''                                    # nothing to pay at this moment
```

You use it like a field, without brackets: `app.paid_total`, `{{ app.due_kind }}`.

### 4.6 A custom QuerySet: write a rule once

"Which services may customers see?" is asked in many places, so the rule is written **once**:

*From your project: `jobs/models.py`*

```python
class JobQuerySet(models.QuerySet):

    def public(self):
        """The services customers may SEE: the worker is active, the service has a category,
        a reviewer approved it, and the worker has an approved skill document for EVERY category.
        Open, assigned and completed services are all public (the list shows a status for each)."""
        links = Job.categories.through.objects.filter(job_id=models.OuterRef('pk'))
        proof = SkillDocument.objects.filter(
            status='approved',
            worker_id=models.OuterRef(models.OuterRef('posted_by_id')),
            category_id=models.OuterRef('category_id'),
        )
        return self.filter(
            models.Exists(links),
            ~models.Exists(links.filter(~models.Exists(proof))),
            review_status='approved',
            posted_by__is_active=True,
        )

    def visible(self):
        """The services a customer may BOOK right now: public AND still open."""
        return self.public().filter(status='open')

    def with_rating(self):
        """Adds the numbers of the service card: stars (or None), review_total and done_total.
        Small sub-queries, not joins, so a service with two categories is not counted twice."""
        reviews = (BookingReview.objects.filter(application__job=models.OuterRef('pk'))
                   .order_by().values('application__job'))
        done = (Application.objects.filter(job=models.OuterRef('pk'), status='completed')
                .order_by().values('job'))
        return self.annotate(
            stars=models.Subquery(reviews.annotate(n=models.Avg('rating')).values('n')),
            review_total=Coalesce(models.Subquery(reviews.annotate(n=models.Count('pk')).values('n')), 0),
            done_total=Coalesce(models.Subquery(done.annotate(n=models.Count('pk')).values('n')), 0),
        )
```

Now every view writes `Job.objects.public()`. Change the rule here and the whole site follows.
(`~` means NOT. `OuterRef` means "the value from the outer query".)

---

## 5. Which file connects to which

### 5.1 How the links are made

| From | To | The line that connects them |
|---|---|---|
| project URLs | app URLs | `path('jobs/', include('jobs.urls'))` |
| URL | view | `path('', JobListView.as_view(), name='job-list')` |
| view | model | `Job.objects.public()` |
| view | template | `template_name = 'jobs/job_list.html'` or `render(request, '...', data)` |
| template | parent template | `{% extends "base.html" %}` |
| template | small piece | `{% include "partials/job_card.html" %}` |
| template | CSS / JS | `{% static 'css/theme.css' %}` |
| template | another page | `{% url 'job-details' job.pk %}` |

**How to follow any page:** look at the address → find it in a `urls.py` → open the view → see which
model it asks and which template it names → open the template. Do this five times and you will know
your project.

### 5.2 Feature by feature

| Feature | Address | View file | Models | Template | CSS / JS |
|---|---|---|---|---|---|
| Home | `/` | `core/views.py` | Job | `core/home.html` | site CSS |
| Sign up, log in | `/accounts/...` | `accounts/views.py` | CustomUser | `accounts/*.html` | site CSS |
| Browse services, filters | `/jobs/` | `jobs/views/services.py` | Job, Category, BookingReview | `jobs/job_list.html` + `partials/job_card.html` | site CSS |
| Post a service | `/jobs/post/` | `jobs/views/services.py` | Job, PriceOption | `jobs/job_form.html` | script inside the template |
| Skill documents | `/jobs/skills/` | `jobs/views/skills.py` | SkillDocument | `jobs/skill_*.html` | site CSS |
| Change a confirmed booking | `/jobs/requests/<id>/change/<action>/` | `jobs/views/changes.py` | Application, AuditLog | `jobs/_booking_change.html` (a piece of two pages) | `desk.css` |
| Cart and booking | `/jobs/cart/`, `/jobs/booking/<id>/` | `jobs/views/bookings.py` | Application, DeliveryAddress | `jobs/cart.html`, `jobs/booking.html` | site CSS |
| My booking | `/jobs/bookings/<id>/` | `jobs/views/bookings.py` | Application, BookingReview | `jobs/booking_detail.html`, list: `jobs/my_applications.html` | `desk.css` |
| Payment, invoice | `/jobs/requests/...`, `/jobs/payment/...` | `jobs/views/payments.py` | Payment | `jobs/invoice.html` | site CSS |
| Worker dashboard | `/jobs/dashboard/` | `jobs/views/workers.py` | Application, Payment | `jobs/worker_dashboard.html` + `_worker_booking.html` + `_worker_side.html` | `desk.css`, `desk.js` |
| Notifications | `/notifications/` | `core/views.py` | Notification | `core/notifications.html` | site CSS |
| Chat | `/chat/...` | `chat/views.py` | ChatMessage | `chat/*.html` | `chat.css`, `chat.js` |
| Admin panel | `/panel/...` | `panel/views.py` | all | `panel/*.html` | `adminlte.css`, `panel.css`, `panel.js` |

The full list of addresses is in [part 12](#12-appendix-every-page-and-every-template).

### 5.3 The CSS files

`templates/base.html` loads them in this order. **A later file wins** when two set the same thing.

| Order | File | Its job |
|---|---|---|
| 1 | `static/css/tokens.css` | colours, fonts and sizes as variables |
| 2 | `static/css/base.css` | basic elements, text, layout |
| 3 | `static/css/components.css` | buttons, cards, forms, badges |
| 4 | `static/css/pages.css` | layouts for single page types |
| 5 | `static/css/odd.css` | the ODDjobBD look |
| 6 | `static/css/theme.css` | the newest look |

Other: `panel.css` (panel colours on top of AdminLTE), `chat.css` (chat box), `desk.css` (sidebar pages:
dashboard, my services, my bookings), `admin_custom.css`
(colours of `/admin/`). Never edit `adminlte.css`: it is somebody else's library.

---

## 6. Learn Django from your own code

### 6.1 Settings

`INSTALLED_APPS` switches apps on. A new app that is not listed does not exist for Django.

```python
AUTH_USER_MODEL = 'accounts.CustomUser'   # we use our own user table
```

Set this **at the very start** of a project. Changing it later is very hard.

### 6.2 URLs

From your `jobs/urls.py`:

```python
path('<int:pk>/', JobDetailsView.as_view(), name='job-details'),
```

- `<int:pk>` takes a number from the address and gives it to the view as `pk` (primary key = id).
- `name` lets you write `{% url 'job-details' job.pk %}` and never type the address by hand.

### 6.3 Asking the database (ORM)

| You write | Means |
|---|---|
| `Job.objects.all()` | every row |
| `Job.objects.filter(status='open')` | rows that match |
| `Job.objects.get(pk=5)` | exactly one row (error if none) |
| `get_object_or_404(Job, pk=5)` | one row, or a "not found" page |
| `.order_by('-date_posted')` | newest first (`-` = reverse) |
| `.filter(title__icontains='fan')` | title contains "fan", any case |
| `.filter(job__posted_by=user)` | follow a connection with two underscores |
| `.count()`, `.exists()` | how many, is there any |
| `.select_related('posted_by')` | fetch the linked user in the same query (fast) |
| `.prefetch_related('categories')` | fetch many-links in one extra query (fast) |

### 6.4 Views: two styles

**A class view** is good for common jobs (list, detail, create, update, delete). Django already wrote
most of it; you fill in the blanks.

*From your project: `jobs/views/services.py`*

```python
class JobListView(ListView):

    model = Job
    template_name = 'jobs/job_list.html'
    context_object_name = 'all_jobs'

    def get_queryset(self):

        # every public service of an active worker: Open, Assigned or Completed (the card shows which).
        # Only the open ones can be added to the cart.
        jobs = (
            Job.objects.public()
            .select_related('posted_by')
            .prefetch_related('categories', APPROVED_SKILLS)
            .with_rating()
            .annotate(closed=Case(When(status='open', then=0), default=1, output_field=IntegerField()))
            .order_by('closed', '-date_posted', '-id')
        )

        # Search
        q = self.request.GET.get('q', '').strip()

        if q:
            jobs = jobs.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(location__icontains=q) |
                Q(c_name__icontains=q) |
                Q(categories__name__icontains=q)      # "home" finds jobs in the Home category
            ).distinct()

        # Category filtering
        category = self.request.GET.get('category', '')

        if category:
            jobs = jobs.filter(
                categories__slug=category
            ).distinct()

        # price, stars and area
        low, high = read_price(self.request.GET.get('min', '')), read_price(self.request.GET.get('max', ''))
        if low is not None:
            jobs = jobs.filter(salary__gte=low)
        if high is not None:
            jobs = jobs.filter(salary__lte=high)
        if self.request.GET.get('stars') in ('3', '4'):
            jobs = jobs.filter(stars__gte=int(self.request.GET['stars']))
        area = self.request.GET.get('area', '').strip()
        if area:
            jobs = jobs.filter(location__icontains=area)

        # Sort (price low to high, high to low). Default stays newest first.
        sort = self.request.GET.get('sort', '')

        if sort in SORT_CHOICES:
            jobs = jobs.order_by('closed', SORT_CHOICES[sort], '-id')    # open services stay first

        return jobs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        get = self.request.GET.get
        context['filtered'] = any(get(name) for name in ('q', 'category', 'min', 'max', 'stars', 'area'))
        # suggestions for the area box
        context['areas'] = Job.objects.public().order_by('location').values_list('location', flat=True).distinct()[:50]
        return context
```

- `model`, `template_name`, `context_object_name` → the blanks.
- `get_queryset` → which rows to show.
- `self.request.GET.get('q', '')` → the `?q=fan` part of the address.

**A function view** is good when there are special steps. You see everything that happens.

*From your project: `jobs/views/bookings.py`*

```python
# The jobs I applied to
# My cart: every service I added, with the total price
# Step 1: Add to cart. The Application row IS the cart item.
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job.objects.visible(), pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')
        return redirect('job-details', pk=pk)

    if request.user.role not in ('customer', 'worker'):
        messages.error(request, 'Only customers and workers can apply.')
        return redirect('job-details', pk=pk)

    if request.method == 'POST':
        # which size / package did the customer choose?
        options = job.options.all()

        if options:
            chosen = options.filter(pk=request.POST.get('option') or 0).first()

            if chosen is None:
                messages.error(request, 'Please choose one of the options first.')
                return redirect('job-details', pk=pk)

            label, price = chosen.label, chosen.price
        else:
            label, price = '', job.salary           # a service with one fixed price

        # get_or_create: a second click finds the old application instead of making a copy
        # "defaults" are used only when a new row is made
        application, created = Application.objects.get_or_create(
            job=job, applicant=request.user, status='cart',
            defaults={'option_label': label, 'price': price},
        )
        if created:
            messages.success(request, 'Added to your cart.')
        else:
            messages.info(request, 'This service is already in your cart.')
        return redirect('cart')

    return redirect('job-details', pk=pk)
```

The pattern to remember:

1. Find the thing (`get_object_or_404`).
2. Check the person may do this.
3. If `POST`: check the data, save, show a message, **redirect**.
4. Else: show the page.

`GET` = only look. `POST` = change something. After a successful `POST` always `redirect`, so that
reloading the page does not save twice.

### 6.5 Forms

A `ModelForm` builds a form from a model, checks the input and saves it.

*From your project: `jobs/forms.py`*

```python
class JobForm(forms.ModelForm):

    class Meta:
        model = Job
        fields = [
            'title',
            'categories',
            'image',
            'c_name',
            'location',
            'salary',
            'description',
        ]

        labels = {
            'title': 'Service Title',
            'categories': 'Select Categories',
            'image': 'Service picture (JPEG, PNG or WebP)',
            'c_name': 'Company Name (if any)',
            'location': 'Service Location',
            'salary': 'Price',
            'description': 'Job Description',
        }

        widgets = {
            # tick boxes: no Ctrl-click needed, works on phones
            'categories': forms.CheckboxSelectMultiple(attrs={'class': 'check-list'}),
            # FileInput (not the default ClearableFileInput): no "Currently: ... Clear" clutter
            'image': forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}),
        }

    def __init__(self, *args, worker=None, **kwargs):
        super().__init__(*args, **kwargs)

        categories = Category.objects.filter(is_active=True)
        self.fields['categories'].help_text = 'Tick one or more categories.'

        # A worker can tick ANY category. The label says which ones are already proved.
        # A service with an unproved category is saved, but customers cannot see it:
        # that rule lives in ONE place, JobQuerySet.public() in models.py.
        if worker is not None:
            proved = worker.verified_category_ids
            self.fields['categories'].label_from_instance = lambda category: (
                f'{category.name} (verified)' if category.pk in proved
                else f'{category.name} (needs a document)'
            )
            self.fields['categories'].help_text = (
                'Tick what the work really is. A service stays hidden until you have an '
                'approved skill document for every category you tick.'
            )

        self.fields['categories'].queryset = categories
        self.fields['categories'].required = True
        self.fields['image'].help_text = 'Optional. A clear photo of your work gets more bookings. Up to 5 MB.'

    def clean_image(self):

        picture = self.cleaned_data.get('image')

        # check only a file chosen just now; on "update" without a new file
        # Django hands back the old picture, which was checked when it was uploaded
        if 'image' in self.files:

            if picture.size > 5 * 1024 * 1024:
                raise forms.ValidationError(
                    'The picture must be 5 MB or smaller.'
                )

            if picture.image.format not in {'JPEG', 'PNG', 'WEBP'}:
                raise forms.ValidationError(
                    'Choose a JPEG, PNG or WebP picture.'
                )

        return picture

    def clean_salary(self):

        price = self.cleaned_data.get('salary')

        # the model accepts any number, so a price of 0 or -50 would be saved
        if price is not None and price <= 0:
            raise forms.ValidationError(
                'The price must be more than zero.'
            )

        return price
```

In a view the life of a form is:

```python
form = BookingReviewForm(request.POST or None)          # empty, or filled with what was sent
if request.method == 'POST' and form.is_valid():        # all checks passed?
    review = form.save(commit=False)                     # build the object, do not save yet
    review.application = app                             # add what the user must not choose
    review.save()
```

### 6.6 Templates

Three tools only:

| Tool | Example | Use |
|---|---|---|
| variable | `{{ job.title }}` | print a value |
| tag | `{% if %}`, `{% for %}`, `{% url %}` | logic |
| filter | `{{ job.salary\|floatformat:"-2" }}` | change how it looks |

**Inheritance:** `base.html` has holes called blocks. A page fills them.

```django
{% extends "base.html" %}
{% block title %}My booking{% endblock %}
{% block content %}
    ... only the middle of the page ...
{% endblock %}
```

**Include:** a piece you use in many places. From your project:

*From your project: `templates/partials/job_card.html`*

```django
{% comment %} Reusable service card. Use: include "partials/job_card.html" with job=job {% endcomment %}
<article class="svc-card">
    <div class="svc-photo">
        {% include "partials/job_photo.html" with job=job size="tile" %}
        {% with first=job.categories.all.first %}
            {% if first %}<span class="svc-chip">{{ first.name }}</span>{% endif %}
        {% endwith %}
        <span class="job-status {{ job.status_key }}">{{ job.status_label }}</span>
    </div>

    <div class="svc-body">
        <h3><a class="svc-link" href="{% url 'job-details' job.pk %}">{{ job.title }}</a></h3>

        <p class="svc-place"><svg class="icon"><use href="#i-pin"></use></svg>{{ job.location }}</p>
        {% if job.done_total is not None %}
        <p class="svc-rate">{% if job.stars %}<span aria-hidden="true">&#9733;</span> <strong>{{ job.stars|floatformat:1 }}</strong> ({{ job.review_total }} review{{ job.review_total|pluralize }}){% else %}No reviews yet{% endif %}{% if job.done_total %} &middot; {{ job.done_total }} job{{ job.done_total|pluralize }} done{% endif %}</p>
        {% endif %}

        <div class="svc-foot">
            <span class="svc-by">
                <span class="avatar sm" aria-hidden="true">{{ job.posted_by.username|slice:":1"|upper }}</span>
                {{ job.posted_by.username }}
                {% if job.is_verified %}{% include "partials/verified_badge.html" %}{% endif %}
            </span>
            <span class="price"><small>From </small>&#2547;{{ job.salary|floatformat:"-2" }}</span>
        </div>
    </div>
</article>
```

It is used like this: `{% include "partials/job_card.html" with job=job %}`.

**Context processors** (`core/context_processors.py`) put data into **every** template, for example
the number on the bell:

*From your project: `core/context_processors.py`*

```python
def notifications(request):
    # the number on the bell in the header (only for a logged-in user)
    if request.user.is_authenticated:
        from core.models import Notification
        return {'unread_count': Notification.objects.filter(
            user=request.user, read_at__isnull=True).count()}
    return {'unread_count': 0}
```

### 6.7 Login, roles and permissions

| Tool | Where | Does |
|---|---|---|
| `@login_required` | function view | must be logged in |
| `LoginRequiredMixin` | class view | the same |
| `UserPassesTestMixin` + `test_func` | class view | your own rule, for example "only workers" |
| `permission_required` | panel views | must have a permission |
| Groups | `setup_roles.py` | a named bundle of permissions |

The whole panel is protected by one small class:

*From your project: `panel/views.py`*

```python
class PanelMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Every panel page: logged in + is_staff + the permission in permission_required.
    The main admin passes (superuser). A sub-admin passes only if their group has it."""

    def has_permission(self):
        return self.request.user.is_staff and super().has_permission()

    def handle_no_permission(self):
        user = self.request.user
        if not user.is_authenticated:
            return super().handle_no_permission()          # not logged in -> login page
        messages.error(self.request, 'You do not have permission to open that page.')
        return redirect('panel:dashboard' if user.is_staff else 'home')
```

Each panel page then needs only one line: `permission_required = 'jobs.view_payment'`.

### 6.8 Security rules your project follows

Learn these. They are what makes a student project look professional.

1. **CSRF token** in every `POST` form: `{% csrf_token %}`. It stops other websites sending forms as you.
2. **Filter by owner**, so changing the number in the address does not show other people's data:

```python
app = get_object_or_404(Application, pk=pk, applicant=request.user)
```

3. **Never trust the browser with money.** The amount is calculated on the server (`app.due_now`),
   and an online payment is checked again with SSLCommerz before it is marked paid.
4. **Private files** (NID, certificates) are not in a public folder. A view checks who asks, then sends the file.
5. **Templates escape text** automatically, so a user cannot inject HTML. Do not use `|safe` on user text.
6. **Lock rows** when two people could do the same thing at once: `select_for_update()` inside
   `transaction.atomic()`.
7. **Secrets** stay in `.env`.

### 6.9 Messages and notifications

- `messages.success(request, 'Saved.')` → a one-time line on the **next page**, for the person who clicked.
- `Notification.send(user, 'booking', 'text', link)` → stays under the bell, for **another** person.

### 6.10 Admin panel

`/admin/` is free with Django: register a model in `admin.py` and you get list, add, edit and delete.
`/panel/` is your own: normal views and templates on top of the AdminLTE design. To add a panel page:

1. a view in `panel/views.py` (copy a `PanelListView`),
2. a line in `panel/urls.py`,
3. a template that extends `panel/base.html`,
4. a link in `partials/_sidebar.html`,
5. the permission in `setup_roles.py` if Staff or Reviewer need it.

### 6.11 JavaScript

Your site works mostly without it. It adds comfort: the menu, the dashboard sidebar (`static/js/desk.js`
shows one part at a time), the post-service steps and the chat. The chat asks the server for new messages every 5 seconds
(`static/js/chat.js`, `setInterval` + `fetch`). Django still does every check.

### 6.12 Tests

A test is code that uses your site and checks the result. It runs on a temporary database.

```powershell
python manage.py test --parallel 6
```

*From your project: `jobs/test_clash.py`*

```python
def test_a_finished_job_frees_the_time(self):
    close = self.request_at(self.job('Pipe', self.plumbing), 1)
    Application.objects.filter(pk=self.first.pk).update(status='completed')
    self.assertEqual(self.act(self.worker, close, 'confirm'), 'booked')
```

Shape of every test: **prepare** data → **do** the action → **assert** (check) the result.

---

## 7. The main stories, step by step

### 7.1 A worker gets verified and posts a service

1. Signs up with role *worker*.
2. Uploads a skill document (`SkillDocument`, status `pending`) → reviewers get a notification.
3. The reviewer ticks the checklist and approves (`SkillReview` row is saved), or asks for more, or rejects.
4. The worker posts a service (`Job`, `review_status='pending'`).
5. The reviewer approves the service.
6. Customers see it only if the reviewer approved it **and** every ticked category has an approved document.

### 7.2 A booking from start to end

| Step | Who | `Application.status` | What else happens |
|---|---|---|---|
| Add to cart | customer | `cart` | price is copied into the booking |
| Book now | customer | `pending` | address and time needed; may offer a price; **chat opens** |
| Reply / new price | worker | `pending` | `counter_price`, `worker_reply` |
| Confirm | worker (or customer accepts the price) | `booked` | time clash is checked; the worker now sees the phone and full address |
| Pay 20% | customer online, or cash that the worker confirms | `booked` | `Payment` row |
| Ask for a new time | customer or worker | `booked` | `new_time`; the old time stays until the other side accepts |
| Mark work done | worker | still `booked` | not possible before the advance; `work_done_at` is saved and the customer is asked |
| "Yes, the work is finished" | customer | `completed` | **chat is read only** now; "Not finished yet" clears `work_done_at` |
| Pay the rest | customer | `completed` | `Payment` row |
| Review | customer | `completed` | `BookingReview` |

No answer from the customer in 48 hours (`CONFIRM_HOURS`)? Then the worker can finish alone.

`cancelled` = the worker declined, the customer cancelled the request, or one side cancelled the confirmed
booking with a reason (`cancelled_by`, `cancel_reason`). The site cannot send money back: if something was
already paid, our staff get a notification.

The moves of a **request** are in a small dictionary in `jobs/views/bookings.py`. This is a clean way to control status:

```python
BOOKING_STEPS = {
    'confirm': ('pending', 'booked'),        # action: (status before, status after)
    'decline': ('pending', 'cancelled'),
    'done': ('booked', 'completed'),         # first press: only asks the customer
    'cancel': ('pending', 'cancelled'),
    'accept-counter': ('pending', 'booked'),
}
```

Changes to a **confirmed** booking are in `jobs/views/changes.py`. There the dictionary says who may do what:

```python
CHANGES = {
    'cancel': ('customer', 'worker'),
    'new-time': ('customer', 'worker'),
    'accept-time': ('customer', 'worker'),
    'keep-time': ('customer', 'worker'),
    'work-ok': ('customer',),
    'work-not-ok': ('customer',),
}
```

Three good ideas to copy from that file: the wrong person gets a 404, the rows are locked before the check,
and the time is checked **twice** (when asking and when accepting), because it may be taken in between.

### 7.3 Online payment

```text
customer presses Pay -> pay_booking saves Payment (pending) -> SSLCommerz page
   -> browser comes back to payment_success -> server asks SSLCommerz "is it real?"
   -> yes: status 'paid', both people get a notification
```

### 7.4 Cash payment

*From your project: `jobs/views/payments.py`*

```python
# The worker got the money in his hand: "Cash received".
# Only the owner of the service can press it, and the AMOUNT is worked out here,
# never taken from the page, so nobody can type a different number.
@login_required
@require_POST
def cash_received(request, pk):
    with transaction.atomic():
        # the lock makes a double click safe: the second click waits, then finds nothing due
        app = get_object_or_404(
            Application.objects.select_for_update().select_related('job', 'applicant'),
            pk=pk, job__posted_by=request.user,
        )
        kind, amount = app.due_kind, app.due_now
        if not kind:
            messages.info(request, 'Nothing is due for this booking right now.')
            return redirect('worker-dashboard')

        # use the row the customer started with "I pay by cash", or make a new one
        payment = (
            Payment.objects.filter(application=app, kind=kind, method='cash', status='pending').first()
            or Payment(application=app, kind=kind, method='cash', tran_id=f'CASH{app.pk}-{uuid.uuid4().hex[:12]}')
        )
        payment.amount = amount
        payment.status = 'paid'
        payment.paid_at = timezone.now()
        payment.save()
        AuditLog.objects.create(actor=request.user, action='payment.cash_received', entity='Payment',
                                entity_id=payment.pk, details=f'{amount} BDT, booking {app.pk}')

    part = 'the 20% advance' if kind == 'advance' else 'the rest'
    Notification.send(
        app.applicant, 'payment',
        f'{request.user.username} received ৳{amount.normalize():f} in cash ({part}) for {app.job.title}. '
        'If you did not pay this, tell the worker.',
        reverse('booking-detail', args=[app.pk]),
    )
    messages.success(request, f'Saved: ৳{amount.normalize():f} received in cash.')
    return redirect('worker-dashboard')
```

Read it slowly. It shows login check, `POST` only, locking, a server-side amount, an audit log, a
notification, a message and a redirect: everything from part 6 in one function.

---

## 8. Practice: build a feature yourself

Feature: **"Save a service"** (favourites). It is **not** in your project. Type it yourself, do not
paste; that is how you learn. These exact files were tried on a copy of your project and the tests
passed.

Before you start, make a branch so your real work is safe:

```powershell
git switch -c practice/favourites
```

Follow this order for **every** feature you ever build:

**Model → migration → view → URL → template → link → test.**

Make a folder `favourites` with this empty file.

`favourites/__init__.py`

Another empty file.

`favourites/migrations/__init__.py`

**Step 1, the model.** One row = one user saved one job.

`favourites/models.py`

```python
from django.conf import settings
from django.db import models


class SavedService(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved')
    job = models.ForeignKey('jobs.Job', on_delete=models.CASCADE, related_name='saved_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            # the same user cannot save the same job twice
            models.UniqueConstraint(fields=['user', 'job'], name='one_save_per_user'),
        ]

    def __str__(self):
        return f'{self.user} saved {self.job}'
```

**Step 2, switch the app on.** Add one line inside `INSTALLED_APPS`.

`job_portal/settings.py`

```python
    'favourites',
```

Then create the table:

```powershell
python manage.py makemigrations favourites
```

```powershell
python manage.py migrate
```

**Step 3, the views.** One shows the list, one saves or removes.

`favourites/views.py`

```python
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from jobs.models import Job

from .models import SavedService


@login_required
def saved_list(request):
    # only MY rows
    rows = SavedService.objects.filter(user=request.user).select_related('job')
    return render(request, 'favourites/saved_list.html', {'rows': rows})


@login_required
@require_POST
def toggle(request, pk):
    job = get_object_or_404(Job.objects.public(), pk=pk)
    row, created = SavedService.objects.get_or_create(user=request.user, job=job)
    if created:
        messages.success(request, 'Saved.')
    else:
        row.delete()                      # pressed again = remove
        messages.info(request, 'Removed.')
    return redirect('saved-list')
```

**Step 4, the addresses.**

`favourites/urls.py`

```python
from django.urls import path

from . import views

urlpatterns = [
    path('', views.saved_list, name='saved-list'),
    path('<int:pk>/', views.toggle, name='saved-toggle'),
]
```

Add this line inside `urlpatterns`, **above** the `core.urls` line.

`job_portal/urls.py`

```python
    path('saved/', include('favourites.urls')),
```

**Step 5, the page.**

`favourites/templates/favourites/saved_list.html`

```django
{% extends "base.html" %}
{% block title %}Saved services{% endblock %}
{% block content %}
<section class="section">
    <div class="container">
        <h1>Saved services</h1>
        {% for row in rows %}
            <div class="card">
                <h3><a href="{% url 'job-details' row.job.pk %}">{{ row.job.title }}</a></h3>
                <form method="post" action="{% url 'saved-toggle' row.job.pk %}">
                    {% csrf_token %}
                    <button class="btn btn-outline btn-sm">Remove</button>
                </form>
            </div>
        {% empty %}
            <p>Nothing saved yet.</p>
        {% endfor %}
    </div>
</section>
{% endblock %}
```

**Step 6, the button.** Put this where you like inside the `content` block of the service page.

`jobs/templates/jobs/job_details.html`

```django
{% if user.is_authenticated %}
<form method="post" action="{% url 'saved-toggle' job.pk %}">
    {% csrf_token %}
    <button class="btn btn-outline">Save / remove</button>
</form>
{% endif %}
```

**Step 7, the test.**

`favourites/tests.py`

```python
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from jobs.models import Category, Job, SkillDocument

from .models import SavedService

User = get_user_model()


class SavedTests(TestCase):

    def test_save_then_remove(self):
        # prepare: a service that customers can see
        worker = User.objects.create_user('w', password='x', role='worker')
        customer = User.objects.create_user('c', password='x', role='customer')
        kind = Category.objects.create(name='Practice', slug='practice')
        SkillDocument.objects.create(worker=worker, title='t', category=kind,
                                     status='approved', document='x.pdf')
        job = Job.objects.create(title='Fan repair', description='d', location='Dhaka',
                                 salary=100, posted_by=worker)
        job.categories.add(kind)
        url = reverse('saved-toggle', args=[job.pk])
        self.client.force_login(customer)

        # do and check
        self.client.post(url)
        self.assertEqual(SavedService.objects.count(), 1)
        self.assertContains(self.client.get(reverse('saved-list')), 'Fan repair')
        self.client.post(url)
        self.assertEqual(SavedService.objects.count(), 0)
```

Run your test:

```powershell
python manage.py test favourites
```

Now open any service, visit `/saved/`, and play. Then add your own improvement: a heart button on the
service card, or the number of saved services in the menu.

To throw the practice away afterwards: commit it on its branch, then `git switch main`.

---

## 9. Build your next project without help

### 9.1 Plan on paper first (one hour saves a week)

1. Write one sentence: "A website where ___ can ___."
2. List the **people** (roles).
3. List the **things** you save. These become models.
4. Draw the lines between them (1:1, 1:N, N:M).
5. For each person list the **pages** they need.
6. Mark the smallest version that works. Build only that first.

### 9.2 The commands to start

```powershell
python -m venv venv
```

```powershell
.\venv\Scripts\Activate.ps1
```

```powershell
pip install django
```

```powershell
django-admin startproject mysite .
```

```powershell
python manage.py startapp shop
```

```powershell
git init
```

Then, in this order: add the app to `INSTALLED_APPS` → make your user model **before the first
migrate** → write `.gitignore` (`venv/`, `.env`, `media/`) → first commit.

### 9.3 Habits that matter

- One small feature at a time, run it, test it, commit it.
- Read the error from the **bottom** line upwards.
- Print things: `print(request.POST)` in a view shows what arrived.
- Try queries in `python manage.py shell`.
- Official help: the Django tutorial and docs at `docs.djangoproject.com`.

### 9.4 A learning path for you

| Week | Learn | Build |
|---|---|---|
| 1 | Python: list, dictionary, function, class | small programs |
| 2 | HTML and CSS | a static page |
| 3 | Django tutorial parts 1–4 | the poll app |
| 4 | models and relations | a book library with borrowing |
| 5 | forms, login, permissions | add users to the library |
| 6 | tests and Git | write 10 tests |
| 7+ | a little JavaScript | part 8 of this guide, then your own idea |

---

## 10. When something breaks

| You see | Usual reason | Fix |
|---|---|---|
| `TemplateDoesNotExist` | wrong folder or name | template goes in `app/templates/app/name.html`; app in `INSTALLED_APPS` |
| `NoReverseMatch` | wrong name in `{% url %}` or missing id | check `urls.py` |
| `no such table` / `relation does not exist` | not migrated | `makemigrations`, `migrate` |
| `403 CSRF verification failed` | missing token | add `{% csrf_token %}` in the form |
| `404` on a page you expect | URL missing, or the owner filter hides the row | check who is logged in |
| `ImportError` / circular import | two files import each other | import inside the function |
| `connection refused` (database) | PostgreSQL is not running or wrong port | start it, check `.env` |
| CSS change not visible | browser cache | press Ctrl + F5 |

---

## 11. Words and self-test

| Word | Simple meaning |
|---|---|
| framework | ready-made structure you build inside |
| ORM | write Python, Django writes SQL |
| migration | a saved step that changes the database |
| queryset | a list of rows you asked for |
| context | the data a view gives to a template |
| mixin | a small class that adds one ability |
| decorator | `@something` above a function, adds a rule |
| transaction | several changes that happen all together or not at all |
| primary key (`pk`) | the unique id of a row |
| static / media | your files / users' uploaded files |

### Test yourself (answers below)

1. Which file decides what `/jobs/cart/` does?
2. What is the difference between `filter` and `get`?
3. Why is the payment amount calculated on the server?
4. What does `related_name='payments'` give you?
5. Why redirect after a `POST`?
6. Where is the rule "which services can customers see"?

**Answers:** 1) `jobs/urls.py` sends it to `CartView` in `jobs/views/bookings.py`.
2) `filter` returns many rows (maybe none); `get` returns exactly one or an error.
3) The browser can be changed by the user. 4) `app.payments.all()`.
5) So a reload does not send the form twice. 6) `JobQuerySet.public()` in `jobs/models.py`.

---

## 12. Appendix: every page and every template

### 12.1 Every address (made from your code)

| Address | Name | View | File | Template | Models used in the view |
|---|---|---|---|---|---|
| `/accounts/signup/` | signup | `signup` | accounts/views.py | accounts/signup.html | - |
| `/accounts/login/` | login | `AccountLoginView` | accounts/views.py | accounts/login.html | - |
| `/accounts/user/` | users | `UserListView` | accounts/views.py | accounts/users.html | CustomUser |
| `/accounts/profileview/` | profileV | `ProfileView` | accounts/views.py | accounts/profile_view.html | Application, DeliveryAddress, Profile, Userinfo |
| `/accounts/profilesetup/` | profileS | `ProfileSetupView` | accounts/views.py | accounts/profile_setup.html | Profile |
| `/accounts/dashboard/` | dashboard | `dashboard_redirect` | accounts/views.py | - | - |
| `/jobs/` | job-list | `JobListView` | jobs/views/services.py | jobs/job_list.html | Category, Job |
| `/jobs/post/` | job-create | `JobCreateView` | jobs/views/services.py | jobs/job_form.html | Job |
| `/jobs/<int:pk>/` | job-details | `JobDetailsView` | jobs/views/services.py | jobs/job_details.html | Application, BookingReview, Job, Userinfo |
| `/jobs/<int:pk>/edit/` | job-update | `JobUpdateView` | jobs/views/services.py | jobs/job_form.html | Job |
| `/jobs/profileform/` | my-profile | `MyProfileView` | jobs/views/workers.py | jobs/profile_form.html | Userinfo |
| `/jobs/profile/` | profile | `ProfileView` | jobs/views/workers.py | jobs/profile.html | Userinfo |
| `/jobs/myjob/` | myjobs | `workerJobview` | jobs/views/services.py | jobs/my_jobs.html | Job |
| `/jobs/<int:pk>/jobdelete/` | job-delete | `JobDeleteView` | jobs/views/services.py | jobs/job_delete.html | Job |
| `/jobs/<int:pk>/apply/` | job-apply | `apply_for_job` | jobs/views/bookings.py | - | Application, Job |
| `/jobs/<int:pk>/applicants/` | job-applicants | `JobApplicantsView` | jobs/views/bookings.py | jobs/job_applicants.html | Application, Job |
| `/jobs/cart/` | cart | `CartView` | jobs/views/bookings.py | jobs/cart.html | Application |
| `/jobs/applied/` | my-applications | `MyApplicationsView` | jobs/views/bookings.py | jobs/my_applications.html | Application |
| `/jobs/booking/<int:pk>/` | booking | `booking` | jobs/views/bookings.py | jobs/booking.html | Application, DeliveryAddress, Job, Notification |
| `/jobs/booking/<int:pk>/address/` | address-edit | `address_edit` | jobs/views/bookings.py | jobs/address_form.html | Application, DeliveryAddress |
| `/jobs/cart/<int:pk>/remove/` | cart-remove | `remove_from_cart` | jobs/views/bookings.py | - | Application |
| `/jobs/skills/` | skill-list | `SkillListView` | jobs/views/skills.py | jobs/skill_list.html | Category, SkillDocument |
| `/jobs/skills/add/` | skill-add | `SkillCreateView` | jobs/views/skills.py | jobs/skill_add.html | Category, SkillDocument |
| `/jobs/skills/<int:pk>/edit/` | skill-edit | `SkillUpdateView` | jobs/views/skills.py | jobs/skill_form.html | SkillDocument |
| `/jobs/skills/<int:pk>/delete/` | skill-delete | `SkillDeleteView` | jobs/views/skills.py | jobs/skill_delete.html | SkillDocument |
| `/jobs/skills/<int:pk>/file/` | skill-file | `skill_file` | jobs/views/skills.py | - | SkillDocument |
| `/jobs/nid/<int:pk>/file/` | nid-file | `nid_file` | jobs/views/skills.py | - | Userinfo |
| `/jobs/workers/<int:pk>/` | worker-profile | `WorkerProfileView` | jobs/views/workers.py | jobs/worker_profile.html | Job, Userinfo |
| `/jobs/dashboard/` | worker-dashboard | `WorkerDashboardView` | jobs/views/workers.py | jobs/worker_dashboard.html | BookingReview, Payment |
| `/jobs/bookings/<int:pk>/` | booking-detail | `booking_detail` | jobs/views/bookings.py | jobs/booking_detail.html | Application, DeliveryAddress, Notification |
| `/jobs/requests/<int:pk>/pay/<slug:kind>/` | booking-pay | `pay_booking` | jobs/views/payments.py | - | Application, DeliveryAddress, Notification, Payment |
| `/jobs/payment/success/` | payment-success | `payment_success` | jobs/views/payments.py | - | Notification, Payment |
| `/jobs/payment/fail/` | payment-fail | `payment_fail` | jobs/views/payments.py | - | - |
| `/jobs/payment/cancel/` | payment-cancel | `payment_cancel` | jobs/views/payments.py | - | - |
| `/jobs/bookings/<int:pk>/invoice/` | invoice | `invoice` | jobs/views/payments.py | jobs/invoice.html | Application, DeliveryAddress |
| `/jobs/requests/<int:pk>/counter/` | booking-counter | `counter_offer` | jobs/views/bookings.py | - | Application, Notification |
| `/jobs/requests/<int:pk>/cash-received/` | cash-received | `cash_received` | jobs/views/payments.py | - | Application, AuditLog, Notification, Payment |
| `/jobs/requests/<int:pk>/change/<slug:action>/` | booking-change | `booking_change` | jobs/views/changes.py | - | Application, AuditLog, Job, Notification |
| `/jobs/requests/<int:pk>/<slug:action>/` | booking-action | `booking_action` | jobs/views/bookings.py | - | Application, Job |
| `/jobs/<int:pk>/repost/` | job-repost | `repost_job` | jobs/views/services.py | - | Job |
| `/panel/` | panel:dashboard | `DashboardView` | panel/views.py | panel/dashboard.html | Application, AuditLog, Job, Payment, SkillDocument |
| `/panel/users/` | panel:user_list | `UserListView` | panel/views.py | panel/user_list.html | - |
| `/panel/users/new/` | panel:user_create | `UserCreateView` | panel/views.py | panel/user_form.html | - |
| `/panel/users/<int:pk>/` | panel:user_detail | `UserDetailView` | panel/views.py | panel/user_detail.html | Application, Job, SkillDocument, Userinfo |
| `/panel/users/<int:pk>/edit/` | panel:user_edit | `UserUpdateView` | panel/views.py | panel/user_form.html | - |
| `/panel/users/<int:pk>/password/` | panel:user_password | `UserPasswordView` | panel/views.py | panel/user_password.html | - |
| `/panel/users/<int:pk>/delete/` | panel:user_delete | `UserDeleteView` | panel/views.py | panel/user_confirm_delete.html | - |
| `/panel/users/<int:pk>/status/` | panel:user_status | `UserStatusView` | panel/views.py | - | - |
| `/panel/services/` | panel:service_list | `ServiceListView` | panel/views.py | panel/service_list.html | Category, Job |
| `/panel/services/<int:pk>/` | panel:service_detail | `ServiceDetailView` | panel/views.py | panel/service_detail.html | Application, Job, SkillDocument |
| `/panel/services/<int:pk>/review/` | panel:service_review | `ServiceReviewView` | panel/views.py | - | Job, Notification |
| `/panel/services/<int:pk>/edit/` | panel:service_edit | `ServiceUpdateView` | panel/views.py | - | Job |
| `/panel/services/<int:pk>/delete/` | panel:service_delete | `ServiceDeleteView` | panel/views.py | - | Job |
| `/panel/categories/` | panel:category_list | `CategoryListView` | panel/views.py | panel/category_list.html | Category |
| `/panel/categories/new/` | panel:category_create | `CategoryCreateView` | panel/views.py | - | Category |
| `/panel/categories/<int:pk>/edit/` | panel:category_edit | `CategoryUpdateView` | panel/views.py | - | Category |
| `/panel/categories/<int:pk>/delete/` | panel:category_delete | `CategoryDeleteView` | panel/views.py | - | Category |
| `/panel/bookings/` | panel:booking_list | `BookingListView` | panel/views.py | panel/booking_list.html | Application |
| `/panel/bookings/<int:pk>/status/` | panel:booking_status | `BookingStatusView` | panel/views.py | - | Application, Notification |
| `/panel/bookings/<int:pk>/delete/` | panel:booking_delete | `BookingDeleteView` | panel/views.py | - | Application |
| `/panel/payments/` | panel:payment_list | `PaymentListView` | panel/views.py | panel/payment_list.html | Payment |
| `/panel/addresses/` | panel:address_list | `AddressListView` | panel/views.py | panel/address_list.html | DeliveryAddress |
| `/panel/addresses/<int:pk>/` | panel:address_detail | `AddressDetailView` | panel/views.py | panel/address_detail.html | DeliveryAddress |
| `/panel/documents/` | panel:document_list | `DocumentListView` | panel/views.py | panel/document_list.html | Userinfo |
| `/panel/documents/<int:pk>/` | panel:document_detail | `DocumentDetailView` | panel/views.py | panel/document_detail.html | Userinfo |
| `/panel/skills/` | panel:skill_list | `SkillDocumentListView` | panel/views.py | panel/skill_list.html | SkillDocument |
| `/panel/skills/<int:pk>/` | panel:skill_detail | `SkillDocumentDetailView` | panel/views.py | panel/skill_detail.html | Category, SkillDocument, SkillReview, Userinfo |
| `/panel/skills/<int:pk>/review/` | panel:skill_review | `SkillDocumentReviewView` | panel/views.py | - | Category, Notification, SkillDocument, SkillReview |
| `/panel/profiles/` | panel:profile_list | `ProfileListView` | panel/views.py | panel/profile_list.html | Profile |
| `/panel/notifications/` | panel:notification_list | `NotificationListView` | panel/views.py | panel/notification_list.html | Notification |
| `/panel/notifications/<int:pk>/delete/` | panel:notification_delete | `NotificationDeleteView` | panel/views.py | - | Notification |
| `/panel/support/` | panel:support_list | `SupportListView` | panel/views.py | panel/support_list.html | - |
| `/panel/support/<int:pk>/` | panel:support_chat | `SupportChatView` | panel/views.py | panel/support_chat.html | - |
| `/panel/activity/` | panel:activity_list | `ActivityLogView` | panel/views.py | panel/activity_list.html | AuditLog |
| `/chat/booking/<int:pk>/` | booking-chat | `booking_chat` | chat/views.py | chat/chat.html | Application |
| `/chat/support/` | support-chat | `support_chat` | chat/views.py | chat/chat.html | - |
| `/` | home | `HomeView` | core/views.py | core/home.html | Job, Profile |
| `/notifications/` | notifications | `NotificationListView` | core/views.py | core/notifications.html | Notification |
| `/notifications/read-all/` | notifications-read-all | `notifications_read_all` | core/views.py | - | Notification |
| `/notifications/<int:pk>/open/` | notification-open | `notification_open` | core/views.py | - | Notification |

### 12.2 Every template and what it uses

| Template | Extends | Includes | CSS / JS |
|---|---|---|---|
| `accounts/templates/accounts/login.html` | base.html | partials/form_body.html | - |
| `accounts/templates/accounts/profile_setup.html` | base.html | - | - |
| `accounts/templates/accounts/profile_view.html` | base.html | partials/verified_badge.html | - |
| `accounts/templates/accounts/signup.html` | base.html | partials/form_body.html | - |
| `accounts/templates/accounts/users.html` | base.html | partials/page_header.html | - |
| `chat/templates/chat/_box.html` | - | chat/_messages.html | - |
| `chat/templates/chat/_messages.html` | - | - | - |
| `chat/templates/chat/chat.html` | base.html | chat/_box.html, partials/page_header.html | css/chat.css, js/chat.js |
| `core/templates/core/home.html` | base.html | partials/job_card.html | - |
| `core/templates/core/notifications.html` | base.html | - | - |
| `jobs/templates/jobs/_booking_change.html` | - | - | - |
| `jobs/templates/jobs/_chat_button.html` | - | - | - |
| `jobs/templates/jobs/_skill_row.html` | - | partials/form_field.html | - |
| `jobs/templates/jobs/_worker_booking.html` | - | jobs/_booking_change.html, jobs/_chat_button.html, partials/job_photo.html, partials/stars.html | - |
| `jobs/templates/jobs/_worker_side.html` | - | - | - |
| `jobs/templates/jobs/address_form.html` | base.html | partials/form_field.html | - |
| `jobs/templates/jobs/booking.html` | base.html | partials/job_photo.html, partials/page_header.html | - |
| `jobs/templates/jobs/booking_detail.html` | base.html | jobs/_booking_change.html, partials/form_body.html, partials/job_photo.html, partials/page_header.html, partials/stars.html | css/desk.css |
| `jobs/templates/jobs/cart.html` | base.html | partials/job_photo.html, partials/page_header.html | - |
| `jobs/templates/jobs/invoice.html` | base.html | - | - |
| `jobs/templates/jobs/job_applicants.html` | base.html | partials/page_header.html | - |
| `jobs/templates/jobs/job_delete.html` | base.html | - | - |
| `jobs/templates/jobs/job_details.html` | base.html | partials/job_photo.html, partials/stars.html, partials/verified_badge.html | - |
| `jobs/templates/jobs/job_form.html` | base.html | partials/form_field.html, partials/option_row.html | - |
| `jobs/templates/jobs/job_list.html` | base.html | partials/job_card.html | - |
| `jobs/templates/jobs/my_applications.html` | base.html | jobs/_chat_button.html, partials/job_photo.html | css/desk.css |
| `jobs/templates/jobs/my_jobs.html` | base.html | jobs/_worker_side.html, partials/job_photo.html | css/desk.css |
| `jobs/templates/jobs/profile.html` | base.html | partials/verified_badge.html | - |
| `jobs/templates/jobs/profile_form.html` | base.html | partials/form_body.html | - |
| `jobs/templates/jobs/skill_add.html` | base.html | jobs/_skill_row.html | - |
| `jobs/templates/jobs/skill_delete.html` | base.html | - | - |
| `jobs/templates/jobs/skill_form.html` | base.html | partials/form_body.html | - |
| `jobs/templates/jobs/skill_list.html` | base.html | jobs/_worker_side.html, partials/verified_badge.html | css/desk.css |
| `jobs/templates/jobs/worker_dashboard.html` | base.html | jobs/_worker_booking.html, jobs/_worker_side.html, partials/job_photo.html, partials/stars.html | css/desk.css, js/desk.js |
| `jobs/templates/jobs/worker_profile.html` | base.html | partials/job_card.html, partials/verified_badge.html | - |
| `panel/templates/panel/activity_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/address_detail.html` | panel/base.html | - | - |
| `panel/templates/panel/address_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/base.html` | - | panel/partials/_footer.html, panel/partials/_header.html, panel/partials/_messages.html, panel/partials/_sidebar.html | css/adminlte.css, css/panel.css, js/adminlte.js, js/panel.js |
| `panel/templates/panel/booking_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/category_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/confirm_delete.html` | panel/base.html | - | - |
| `panel/templates/panel/dashboard.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pay_badge.html | - |
| `panel/templates/panel/document_detail.html` | panel/base.html | panel/partials/_avatar.html | - |
| `panel/templates/panel/document_list.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pagination.html | - |
| `panel/templates/panel/form.html` | panel/base.html | - | - |
| `panel/templates/panel/notification_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/partials/_avatar.html` | - | panel/partials/_avatar.html | - |
| `panel/templates/panel/partials/_footer.html` | - | - | - |
| `panel/templates/panel/partials/_header.html` | - | panel/partials/_avatar.html | - |
| `panel/templates/panel/partials/_info_box.html` | - | - | - |
| `panel/templates/panel/partials/_messages.html` | - | - | - |
| `panel/templates/panel/partials/_pagination.html` | - | - | - |
| `panel/templates/panel/partials/_pay_badge.html` | - | - | - |
| `panel/templates/panel/partials/_sidebar.html` | - | - | - |
| `panel/templates/panel/partials/_skill_badge.html` | - | - | - |
| `panel/templates/panel/payment_list.html` | panel/base.html | panel/partials/_info_box.html, panel/partials/_pagination.html, panel/partials/_pay_badge.html | - |
| `panel/templates/panel/profile_list.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pagination.html | - |
| `panel/templates/panel/service_detail.html` | panel/base.html | - | - |
| `panel/templates/panel/service_list.html` | panel/base.html | panel/partials/_pagination.html | - |
| `panel/templates/panel/skill_detail.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_skill_badge.html | - |
| `panel/templates/panel/skill_list.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pagination.html, panel/partials/_skill_badge.html | - |
| `panel/templates/panel/support_chat.html` | panel/base.html | chat/_box.html, panel/partials/_avatar.html | css/chat.css, js/chat.js |
| `panel/templates/panel/support_list.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pagination.html | - |
| `panel/templates/panel/user_confirm_delete.html` | panel/base.html | - | - |
| `panel/templates/panel/user_detail.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_skill_badge.html | - |
| `panel/templates/panel/user_form.html` | panel/base.html | - | - |
| `panel/templates/panel/user_list.html` | panel/base.html | panel/partials/_avatar.html, panel/partials/_pagination.html | - |
| `panel/templates/panel/user_password.html` | panel/base.html | - | - |
| `templates/admin/base_site.html` | admin/base_site.html | - | css/admin_custom.css |
| `templates/admin/index.html` | admin/index.html | admin/nav_sidebar.html | - |
| `templates/base.html` | - | partials/brand.html, partials/icons.html, partials/navigation.html | css/tokens.css, css/base.css, css/components.css, css/pages.css, css/odd.css, css/theme.css, js/main.js |
| `templates/partials/brand.html` | - | - | - |
| `templates/partials/form_body.html` | - | partials/form_field.html | - |
| `templates/partials/form_field.html` | - | - | - |
| `templates/partials/icons.html` | - | - | - |
| `templates/partials/job_card.html` | - | partials/job_photo.html, partials/verified_badge.html | - |
| `templates/partials/job_photo.html` | - | - | - |
| `templates/partials/navigation.html` | - | - | - |
| `templates/partials/option_row.html` | - | - | - |
| `templates/partials/page_header.html` | - | - | - |
| `templates/partials/stars.html` | - | - | - |
| `templates/partials/verified_badge.html` | - | - | - |
