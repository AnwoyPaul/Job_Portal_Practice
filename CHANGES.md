# Change log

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
- Staff and skill reviewer changes (left out on request), including: Staff can approve services in `/admin/`.
- Confirming a booking does not check for a time clash with the worker's other services.
- Approved skill certificates can be opened by logged-in users.
- No payment server callback (IPN): if the browser never returns, the payment is not recorded.
- Nearby search by distance and estimated total.
