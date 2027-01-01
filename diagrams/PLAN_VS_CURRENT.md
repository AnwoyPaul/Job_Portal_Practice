# First plan (ShebaGo PDF) compared with the current project (ODDJobBD)

The diagrams show only what the **current project** really does.
Nothing from the "Not built" list appears in any diagram.

Codes: **U** use case, **A** activity, **S** swim-lane, **D** data flow, **E** ER, **C** class.

## 1. Built as planned

| Requirement in the plan | How it works now | Diagrams |
|---|---|---|
| Register, log in, roles | Customer or Worker signs up. Admin creates staff and reviewers. The server checks the role on each page | A01, S01, D21 |
| Skill proof upload | PDF, PNG or JPEG, up to 5 MB, private file, status Pending | A02, S02, D22 |
| Skill review | Oldest first, 3-point checklist, approve / reject / more information, reason and history are saved | A02, S02, D22 |
| No service before approval | A worker needs an approved skill document before posting | A03, S03, D23 |
| Search services | By text, category, area, price and rating. Sort by newest, price or best rated. Cards show stars and finished jobs | A04, S04, D23 |
| Price offer | Customer offers, worker accepts or declines, the agreed price is saved | A05, S05, D24 |
| Cancel a booking with a reason | Customer or worker, until the worker says the work is finished. The service opens again. Staff are told if money was already paid | U01, A11, S11, D24 |
| Customer confirms the work | "Yes" or "Not finished yet". No answer in 48 hours: the worker can finish alone | U01, A09, S09, D25 |
| No double booking | The worker cannot confirm two jobs within 2 hours | A06, S06, D24 |
| Online payment | SSLCommerz sandbox. The server checks status, ID, amount and currency. A repeated message is ignored | A07, S07, D25 |
| Review | One review for each completed booking, 1 to 5 stars | A09, S09, D25 |
| Notifications, invoice, history | Inside the website | A09, D25, D26 |
| Suspend an account | Staff or admin, with a reason | S01, D21 |
| Payment monitoring, activity log | Admin sees both, staff sees payments | U02, D26 |

## 2. Built, but different from the plan

| Plan | Now |
|---|---|
| No advance payment | Customer pays 20% first. Without it the worker cannot mark the work done |
| Cash payment | Customer says "I will pay in cash", worker presses "Cash received", customer gets a notification |
| Database rule stops time clashes | The code checks for a confirmed job within 2 hours |
| More booking states (in progress, waiting for customer) | cart, pending, booked, completed, cancelled |
| Block single dates | Worker sets working days and hours |
| Django Admin | Own admin panel (AdminLTE) |
| Only skills are reviewed | Skills **and** each service are reviewed |

## 3. Extra features that were not in the first version of the plan

Worker's new price, asking for a new time, booking chat (from the request until the end), support chat, price options, cart, Staff role, repost a service.

## 4. Not built (the project is lacking these)

**Booking and problems**
- Report a problem / dispute
- Automatic refund and a cancellation fee
- Offer ends after 24 hours, or the customer takes the offer back
- "In progress" status and photo proof of the work

**Search and price**
- Nearby search by distance, worker's service area
- Sort by distance
- Travel fee, minimum charge, estimated total

**Account, payment and admin**
- "Forgot password" for users
- SSLCommerz IPN (a server-to-server payment message) and a payment events log
- Report export
- Worker blocks single dates

**Other**
- AI service finder and FAQ
- Putting the website online (deployment)

If you build one of these later, its diagram must be added or changed too.
