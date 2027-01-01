"""jobs/views was one long file. It is now one file per topic.

Everything is imported here, so "from jobs.views import CartView" still works.
A new view goes in the file of its topic AND in the list below.
"""
from .common import (  # noqa: F401
    APPROVED_SKILLS,
    reviewers,
    can_see_worker,
    approved_documents,
    tell,
)
from .services import (  # noqa: F401
    send_for_review,
    SORT_CHOICES,
    JobListView,
    JobDetailsView,
    VerifiedWorkerMixin,
    PriceOptionsMixin,
    JobCreateView,
    JobUpdateView,
    repost_job,
    JobDeleteView,
    workerJobview,
)
from .skills import (  # noqa: F401
    MAX_SKILL_DOCS,
    notify_reviewers,
    SkillWorkerMixin,
    SkillListView,
    SkillCreateView,
    SkillUpdateView,
    SkillDeleteView,
    skill_file,
    nid_file,
)
from .bookings import (  # noqa: F401
    apply_for_job,
    remove_from_cart,
    CartView,
    booking,
    read_offer,
    schedule_problem,
    BOOKING_STEPS,
    booking_action,
    counter_offer,
    booking_detail,
    address_edit,
    MyApplicationsView,
    JobApplicantsView,
)
from .changes import (  # noqa: F401
    booking_change,
)
from .payments import (  # noqa: F401
    sslcommerz_urls,
    pay_booking,
    cash_received,
    payment_success,
    payment_fail,
    payment_cancel,
    payment_ended,
    invoice,
)
from .workers import (  # noqa: F401
    MyProfileView,
    ProfileView,
    WorkerProfileView,
    WorkerDashboardView,
)
