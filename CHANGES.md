# Change log

## Easier profile pages and a customer dashboard (2 January 2027)

No database change. The two profile forms still save to their own tables (`Profile` and `Userinfo`).

| File | What |
|---|---|
| `jobs/forms.py`, `job_form.html` | category boxes: the name with a small tag under it, the verified ones first. `UserInfoForm` has no second photo box any more, starts with the sign-up name and says if an NID is already saved |
| `accounts/_edit_tabs.html` (new), `profile_setup.html`, `profile_form.html` | one "Edit profile" with two tabs for workers; "Update worker info" left the menu |
| `jobs/views/workers.py` | "Profile saved." message on the second tab too |
| `jobs/views/bookings.py`, `_customer_overview.html` (new), `my_applications.html` | customer dashboard: `/jobs/applied/?show=overview` |
| `profile_view.html`, `worker_profile.html` | the numbers are links |
| `home.html`, `base.html`, `_worker_side.html` | photo and name open my profile; "My dashboard" link |
| `job_details.html`, `booking_detail.html`, `_worker_name.html` (new) | the worker's photo / name opens the worker's profile |
| `static/css/theme.css` | styles for the above |

## Customer reviews on the worker profile (2 January 2027)

`WorkerProfileView` (`jobs/views/workers.py`) and `worker_profile.html`: average stars at the top, and the newest 20 reviews
of all the worker's services under the services (stars, customer, date, service, comment). No database change.

## Error fixes (2 January 2027)

The service, booking, cart and dashboard pages showed an error because the local database was missing migration `0024`.
Fixed by running `python manage.py migrate` (no code change). Run it on every other database too.

| File | What |
|---|---|
| `jobs/views/bookings.py`, `cart.html` | a service that is hidden or taken says "Not available now" in the cart (its link gave "not found") and is not in the total |
| `panel/views.py` | `BookingStatusView`: reopening an old booking while the customer has a newer active one gives a message, not a server error |
| `jobs/test_error_fixes.py` | new: tests for both |

## Reschedule, cancel, filters, ratings on cards, customer confirms the work (1 January 2027)

**Run `python manage.py migrate` once** (`jobs/migrations/0024_booking_changes.py`: five new empty columns on the booking,
old rows are not changed).

- **Another time**: on a confirmed booking the customer or the worker asks for a new time. The old time stays until the
  other side accepts. The rules for a time (future, working hours, 2 hours between jobs) are checked when asking AND when accepting.
- **Cancel a confirmed booking**: both sides can, with a reason, until the worker says the work is finished.
  The service opens again. The site cannot send money back: if something was already paid, our staff get a notification.
- **The customer confirms the work**: "Mark work done" is now a question to the customer ("Yes" or "Not finished yet").
  The rest of the money is due after "Yes". No answer in 48 hours (`CONFIRM_HOURS`): the worker can finish alone.
- **Service list**: filters for area, price and rating, and "Best rated" sorting (open services still come first).
- **Service card**: stars, number of reviews and finished jobs of THIS service (same numbers as its details page).

| File | What |
|---|---|
| `jobs/models.py` | new booking fields, `can_finish_alone`, `asks_customer`, `with_rating()` |
| `jobs/views/changes.py` | new: `booking_change` (new time, cancel, confirm the work) |
| `jobs/views/bookings.py` | `done` asks the customer first; `schedule_problem` can skip the booking that is moved |
| `jobs/views/payments.py` | an online payment that arrives after a cancel is reported to our staff |
| `jobs/views/services.py`, `workers.py`, `core/views.py` | filters, sorting, numbers for the cards, new-time questions |
| `jobs/urls.py` | `requests/<id>/change/<action>/` |
| `_booking_change.html` | new: the "Change the time" and "Cancel the booking" part, used by both sides |
| `booking_detail.html`, `_worker_booking.html`, `my_applications.html`, `worker_dashboard.html`, `job_list.html`, `job_card.html`, `theme.css` | buttons, filters, rating line |
| `jobs/test_changes.py` | new tests. Older tests: "done" now also needs the customer's yes, the service list needs one more query |

## Chat from the request, sidebar pages (1 January 2027)

This part needs no migration. Booking, payment and review rules are the same.

- **Chat** opens when the customer sends the request (before: after the worker confirms), so both can agree on
  the time, the price or a cash advance. Read only after the work is done or the request is cancelled.
  The phone number and full address are still hidden until the worker confirms.
- **Worker dashboard**: a sidebar with numbers and one part at a time: overview, new requests, jobs to do,
  payments due, finished, post again, payment history. Long lists have a search box.
- **My services** and **Skill documents** use the same sidebar.
- **My bookings** (customer): the same look. `?show=due`, `pending`, `booked`, `completed`, `cancelled` shows one list.

| File | What |
|---|---|
| `chat/views.py` | which booking statuses can open and write in the chat |
| `jobs/views/common.py` | `worker_desk()` (code moved from the dashboard view), `unread_chats()` ("New" mark) |
| `jobs/views/workers.py`, `services.py`, `skills.py` | send the sidebar lists to the page |
| `jobs/views/bookings.py` | `MyApplicationsView`: lists for the sidebar; text after confirming |
| `_worker_side.html`, `_chat_button.html`, `desk.css`, `desk.js` | new: sidebar, chat button, look, one part at a time |
| `worker_dashboard.html`, `my_applications.html`, `my_jobs.html`, `skill_list.html`, `_worker_booking.html`, `booking_detail.html` | new layout, chat button on waiting requests |
| `theme.css` | styles of the old dashboard removed |
| `chat/tests.py`, `jobs/test_booking_detail.py` | tests for the new rule and the lists |

## Chat (31 December 2026)

Run on every database (already done on the local one): `python manage.py migrate`, then
`python manage.py setup_roles` (lets the Staff group read and answer support chats).

- **Booking chat**: the customer and the worker of one booking. Opened when the booking was confirmed (changed above),
  read only after "Mark work done". Nobody else can open it, not even staff.
- **Support chat**: every customer or worker with our staff. Always open. The user sees "Support", not the staff name.
- No extra server or library: the page asks for new messages every 5 seconds.

| File | What |
|---|---|
| `chat/` (new app) | `ChatMessage` model, both chats in `views.py`, page, tests |
| `static/js/chat.js`, `static/css/chat.css` | send without reload, look of the chat |
| `panel/views.py` | `SupportListView` (inbox, waiting chats first), `SupportChatView`, dashboard card |
| `panel` templates | `support_list.html`, `support_chat.html`, sidebar link, Chat button on a user's page |
| `core/models.py` | notification type `chat` (migration `0003`) |
| `setup_roles.py` | chat permissions for Staff |
| `jobs/views/bookings.py` | only the message after confirming changed |
| `booking_detail.html`, `_worker_booking.html`, `templates/base.html` | chat buttons and links |

## Views split and reviewer checklist (31 December 2026)

Run `python manage.py migrate` on every database (already done on the local one): migration `0023`.

### `jobs/views.py` is now a folder
The code was moved, not rewritten. `from jobs.views import ...` works as before.

| File in `jobs/views/` | Topic |
|---|---|
| `common.py` | helpers used by more than one file |
| `services.py` | browse, details, post, edit, delete, repost |
| `skills.py` | skill documents and private files |
| `bookings.py` | cart, booking page, address, offers, confirm |
| `payments.py` | SSLCommerz, cash, invoice |
| `workers.py` | worker details, profile, dashboard |
| `__init__.py` | the list of all views |

Older entries below that say `jobs/views.py` now mean one of these files.

### Reviewer
- `jobs/models.py`: status `more_info`, new model `SkillReview` (checklist and note, one row for each decision).
- `panel/views.py` `SkillDocumentReviewView`: approving needs all three ticks; "Ask for more" needs a message.
- `skill_detail.html` (panel): checklist, three buttons, history. `partials/_skill_badge.html`: new.
- `jobs/views/skills.py`, `skill_list.html`: the worker reads the message, fixes the document and sends it again.
- `panel/test_checklist.py`: new. Older tests that approve a document now send the ticks.

## Staff and Skill Reviewer, steps 1-4 (31 December 2026)

No migration. Run `python manage.py setup_roles` once on every database (already done on the local one).

- `panel/views.py` `may_manage`: staff can suspend and edit customers and workers only, not colleagues or admins.
  `accounts/admin.py` follows the same rule in `/admin/`.
- `jobs/models.py` `Job.has_history`: a service with bookings or payments cannot be deleted by anybody
  (website, panel and `/admin/`).
- `panel/views.py` `waiting_first`: skill documents and services that wait for review come first, oldest on top.
- `user_list.html`, `user_detail.html`: buttons that would be refused are hidden.
- `panel/test_roles.py`: new tests.

## Double-booking check (31 December 2026)

A worker cannot have two confirmed bookings less than 2 hours apart, across all their services.
Change the length in one place: `SLOT_HOURS` in `jobs/models.py`. No migration is needed.

- `jobs/models.py` `Application.clashes`: finds confirmed bookings too close to a time.
- `jobs/views.py` `schedule_problem`: the customer cannot ask for a taken time.
- `jobs/views.py` `booking_action`: checked again when the booking is confirmed, with the worker's row locked.
- `panel/views.py` `BookingStatusView`: the admin follows the same rule.
- `jobs/test_clash.py`: new tests.

## Second round: cash, dashboard, admin payments, new look (31 December 2026)

### Setup needed
- `python manage.py migrate` (adds `method` = online / cash to payments, migration `0022`).
- `python manage.py setup_roles` lets the Staff group open the Payments page. It resets the Staff and
  Skill Reviewer groups to the list in `setup_roles.py`.

### How paying works now
1. The worker confirms the booking. 20% is due.
2. Online: the customer pays and it is saved by itself.
   Cash: the customer presses "I will pay the worker in cash", and the worker presses "Cash received".
   The worker can also press it without waiting for the customer.
3. Only then can the worker press "Mark work done".
4. The rest is paid the same way, online or cash.

### Backend changes

| File | Change |
|---|---|
| `jobs/models.py` | `Payment.method`; `due_kind`, `due_now`, `cash_waiting` on a booking; `unproved_categories`, `unticked_categories` on a service |
| `jobs/views.py` `pay_booking` | "Pay in cash" saves a waiting payment and tells the worker |
| `jobs/views.py` `cash_received` (new) | The worker confirms the cash; the amount is worked out on the server; saved in the activity log |
| `jobs/views.py` `booking_action` | "Mark work done" needs the 20% advance |
| `jobs/views.py` `payment_success` | An online payment cancels a waiting cash row |
| `jobs/views.py` `WorkerDashboardView` | Lists for the four tabs, money totals, last payments |
| `jobs/views.py` `send_for_review` | Tells the worker when a service is hidden and why |
| `jobs/forms.py` `JobForm` | Every category can be ticked; the label says "verified" or "needs a document" |
| `jobs/admin.py` | Without the reviewer permission, the review status is read only in `/admin/` |
| `panel/views.py`, `panel/urls.py` | Payments page (read only), money on the dashboard, paid and due on bookings |
| `setup_roles.py` | Staff may view payments |

### Page changes
- `worker_dashboard.html` (rewritten) and `_worker_booking.html` (new): money tiles, tabs, dues, payment history.
- `booking_detail.html`, `invoice.html`: cash button, payment method.
- `job_form.html`, `my_jobs.html`: which category still needs a document.
- `home.html`, `tokens.css`, `theme.css` (new): new colours and look.
- Admin panel: `payment_list.html` (new), sidebar, dashboard, `panel.css` (it existed but was never loaded).
- `service_detail.html` (panel): warns the reviewer when the text and the category do not match.

### Tests
- `jobs/test_cash.py`: new. `jobs/test_verification.py`: any category can be posted, unverified ones stay hidden.
- Booking tests now pay the advance before "done".

## Branch `fix/demo-edits` (31 December 2026)

See every changed line with `git diff main`.

### Setup needed
- Database: migration `jobs/0021_worker_reply.py` adds two columns to bookings. Run `python manage.py migrate`.
- Payment keys live in `.env` (not in Git): `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWORD`, `SSLCOMMERZ_SANDBOX`.
  Write the values without `< >` brackets.

### Backend changes

| File | Change | Why |
|---|---|---|
| `job_portal/settings.py` | Reads the three `SSLCOMMERZ_*` values | "Pay now" crashed |
| `.env.example` | Added the three names, no values | So others know what to set |
| `jobs/views.py` `pay_booking` | Email over 50 characters is replaced by a placeholder; name cut to 50 | The sandbox refused the payment |
| `jobs/views.py` `JobDeleteView` | A service with bookings or payments cannot be deleted | Deleting it erased payments and reviews |
| `jobs/views.py` `SkillCreateView` | One "kind of work" applies to all documents on the page | Edit request |
| `jobs/views.py` `booking_action` | New `accept-counter` step | Customer accepts the worker's price |
| `jobs/views.py` `counter_offer` (new) | Worker replies with a message and/or a new price | Edit request |
| `jobs/views.py` `invoice` (new) | Printable invoice for the customer and worker of an accepted booking | Demo invoice |
| `jobs/models.py` | `counter_price`, `worker_reply`; public status is Open / Assigned / Closed | Edit requests |
| `jobs/urls.py` | Two new addresses: counter offer and invoice | |

### Page changes
- `booking.html`: day and time picker and offer box on the left, summary on the right.
- `worker_dashboard.html`: reply or counter offer; phone and address hidden until confirmed; invoice link.
- `job_applicants.html`: phone, address and map hidden until confirmed.
- `booking_detail.html`, `my_applications.html`: worker's reply, "Rate this service", invoice link.
- `job_details.html`: "Closed" wording.
- `job_form.html`: shows your working days and hours.
- `skill_add.html`, `_skill_row.html`: kind of work chosen once.
- `profile_setup.html`: day buttons, hour presets, time lists.
- `profile_view.html`, `static/css/odd.css`: long text stays inside its box; new styles.
- `invoice.html`: new.

### Tests
- `jobs/test_booking_detail.py`: expects "Closed" instead of "Completed".
- `jobs/test_demo_edits.py`: new tests for the changes above.

### Checked, no code change
- **Category loophole:** a worker can only choose categories that have an approved skill document, and a
  service is shown only if every one of its categories is approved. In the local data, the account `Worker`
  has approved documents for Appliance Repair, Electrical and Home Services, so all three are offered.
- **Reviews:** they do not depend on payment. The form appears after the worker presses "Mark work done".

### Not done
- Approved skill certificates can be opened by logged-in users.
- No payment server callback (IPN): if the browser never returns, the payment is not recorded.
- Nearby search by distance and estimated total.
