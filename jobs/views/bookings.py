"""Cart, booking page, address, offers, confirm / decline / done, one booking."""
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import floatformat
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from core.models import Notification

from ..forms import BookingReviewForm, DeliveryAddressForm
from ..models import Application, DeliveryAddress, Job
from .common import tell, unread_chats


# Apply for a job. The customer gives the address FIRST:
# the Application is saved only after the address form is valid.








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


# Remove one service from my cart (only items still in the cart)
@login_required
def remove_from_cart(request, pk):

    item = get_object_or_404(
        Application, pk=pk, applicant=request.user, status='cart'
    )

    if request.method == 'POST':
        item.delete()
        messages.success(request, 'Removed from your cart.')

    return redirect('cart')


class CartView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/cart.html'
    context_object_name = 'cart_items'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user, status='cart')
            .select_related('job')
            .order_by('-date_applied')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # a service can close or be hidden while it waits in the cart: then it has no link and no "Book now"
        items = context['cart_items']
        can_book = set(Job.objects.visible().filter(
            pk__in=[item.job_id for item in items]).values_list('pk', flat=True))
        for item in items:
            item.available = item.job_id in can_book
        # each item has its own price (the option the customer chose)
        context['total_price'] = sum(item.amount for item in items if item.available)
        return context


# Step 3: the Booking page (checkout): saved address + price + confirm.
# Step 3: the Booking page (checkout): saved address + price + confirm.
@login_required
def booking(request, pk):

    # only the person who applied can open their own booking
    app = get_object_or_404(Application, pk=pk, applicant=request.user)

    if app.status != 'cart':
        messages.info(request, 'You already sent this booking.')
        return redirect('my-applications')

    # the worker was suspended or lost verification after the service went into the cart
    if not Job.objects.visible().filter(pk=app.job_id).exists():
        messages.error(request, 'This service is not available any more.')
        return redirect('cart')

    # the user's saved address, or None if he has not added one yet
    address = DeliveryAddress.objects.filter(user=request.user).first()

    if request.method == 'POST':

        # no address yet: send him to the address form first
        if address is None:
            messages.warning(request, 'Please add your service address first.')
            return redirect('address-edit', pk=app.pk)

        # which button was pressed? ("book" or "pay")
        action = request.POST.get('action')

        if action == 'book':
            try:
                when = forms.DateTimeField().clean(request.POST.get('scheduled_for', ''))
                problem = schedule_problem(app.job.posted_by, when)
            except forms.ValidationError:
                problem = 'Choose the date and time you need the service.'
            if problem:
                messages.error(request, problem)
                return redirect('booking', pk=app.pk)

            # an optional offer: "I will pay this much instead of the listed price"
            offer, problem = read_offer(request.POST.get('offer', ''), app.amount)
            if problem:
                messages.error(request, problem)
                return redirect('booking', pk=app.pk)

            with transaction.atomic():
                # lock the service: two customers cannot take it at the same moment
                job = Job.objects.select_for_update().get(pk=app.job_id)
                if not Job.objects.visible().filter(pk=job.pk).exists():
                    messages.error(request, 'Someone else has just booked this service.')
                    return redirect('cart')
                app.status, app.scheduled_for, app.offer_price = 'pending', when, offer
                app.save()
                job.sync_status()

            what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
            price = f'for ৳{app.amount.normalize():f}'
            if offer:
                price = f'and offers ৳{offer.normalize():f} (listed: ৳{app.amount.normalize():f})'
            Notification.send(
                app.job.posted_by, 'offer' if offer else 'booking',
                f'{request.user.username} asks to book {what} {price}.',
                reverse('worker-dashboard'),
            )
            tell(request.user, app, 'Your booking is pending', 'my-applications')
            messages.success(request, 'Request sent. It is pending until the worker confirms.')
            return redirect('my-applications')

        if action == 'pay':
            # you pay AFTER the worker confirms (so nobody has to be refunded)
            messages.info(request, 'Send the request with Book now. When the worker confirms, you pay 20% as an advance on your booking page.')

    return render(request, 'jobs/booking.html', {
        'application': app,
        'job': app.job,
        'address': address,
        'worker_profile': getattr(app.job.posted_by, 'profile', None),
        'earliest': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
    })


def read_offer(text, listed):
    """The customer's offer as a Decimal (or None for "no offer") and a problem text ('' when fine)."""
    text = text.strip()
    if not text:
        return None, ''
    try:
        offer = Decimal(text)
        if not offer.is_finite():                    # "nan" and "inf" are not prices
            raise InvalidOperation
        offer = offer.quantize(Decimal('0.01'))      # a huge number like 1e99 fails here too
    except InvalidOperation:
        return None, 'Write your offer as a number, for example 450.'
    smallest = (listed / 2).quantize(Decimal('0.01'))
    if offer < smallest:
        return None, f'Your offer must be at least half of the listed price (৳{smallest.normalize():f}).'
    if offer > Decimal('99999999'):
        return None, 'That offer is too big.'
    # the same as the listed price is not an offer
    return (None if offer == listed else offer), ''


def schedule_problem(worker, when, skip=None):
    """Why this time cannot be booked, or '' when it can. skip = the booking that is being moved."""
    if when <= timezone.now():
        return 'Choose a time in the future.'
    if Application.clashes(worker, when, skip).exists():
        return (f'The worker already has a job near that time. '
                f'Choose a time at least {Application.SLOT_HOURS} hours before or after.')
    profile = getattr(worker, 'profile', None)
    if profile is None:
        return ''
    local = timezone.localtime(when)
    day = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')[local.weekday()]
    if profile.day_keys and day not in profile.day_keys:
        return f'The worker works on: {profile.work_days_text}.'
    if profile.work_from and not profile.work_from <= local.time() <= profile.work_to:
        return f'The worker works from {profile.work_from:%H:%M} to {profile.work_to:%H:%M}.'
    return ''


# The worker answers or finishes; the customer can cancel while it is pending.
# action: (status before, status after)
BOOKING_STEPS = {
    'confirm': ('pending', 'booked'),
    'decline': ('pending', 'cancelled'),
    'done': ('booked', 'completed'),
    'cancel': ('pending', 'cancelled'),
    'accept-counter': ('pending', 'booked'),       # the customer accepts the worker's price
}


@login_required
@require_POST
def booking_action(request, pk, action):
    if action not in BOOKING_STEPS:
        raise Http404
    before, after = BOOKING_STEPS[action]
    # "cancel" and "accept-counter" belong to the customer, the others to the owner of the service
    by_customer = action in ('cancel', 'accept-counter')
    owner = {'applicant': request.user} if by_customer else {'job__posted_by': request.user}
    back = 'my-applications' if by_customer else 'worker-dashboard'

    with transaction.atomic():
        app = get_object_or_404(Application.objects.select_related('job'), pk=pk, **owner)
        job = Job.objects.select_for_update().get(pk=app.job_id)
        app.refresh_from_db()
        if app.status != before:
            messages.error(request, 'This booking has already changed.')
            return redirect(back)
        if after == 'booked':
            # Two customers can ask for the same time, but only one can be confirmed.
            # Locking the worker's row makes a second confirmation wait, so it sees the first one.
            get_user_model().objects.select_for_update(no_key=True).get(pk=job.posted_by_id)
            if Application.clashes(job.posted_by, app.scheduled_for, skip=app.pk).exists():
                messages.error(request, f'The worker already has a confirmed job within {Application.SLOT_HOURS} hours '
                                        'of this time, so this request cannot be confirmed.')
                return redirect(back)
        if action == 'accept-counter':
            if not app.counter_price:
                messages.error(request, 'The worker has not sent a new price.')
                return redirect(back)
            app.price = app.counter_price
        # the 20% advance comes first (online or cash), only then can the work be finished
        if action == 'done' and not app.advance_paid:
            messages.error(request, 'The 20% advance is not paid yet. Take it in cash and press "Cash received", '
                                    'or wait for the online payment.')
            return redirect(back)
        # "done" is only a question first: the customer confirms it (changes.py, work-ok)
        if action == 'done' and not app.can_finish_alone:
            if app.work_done_at:
                messages.info(request, 'Waiting for the customer to confirm. If there is no answer in '
                                       f'{Application.CONFIRM_HOURS} hours, you can finish it yourself.')
                return redirect(back)
            app.work_done_at, app.new_time, app.new_time_by = timezone.now(), None, ''
            app.save(update_fields=['work_done_at', 'new_time', 'new_time_by'])
            tell(app.applicant, app, 'The worker finished the work. Please confirm it', 'booking-detail', (app.pk,))
            messages.success(request, 'Sent. The booking is finished when the customer confirms the work.')
            return redirect(back)
        app.status = after
        if action == 'confirm':
            app.counter_price = None             # the worker took the customer's side of the deal
            if app.offer_price:
                app.price = app.offer_price      # confirming = accepting the offer: this is now the agreed price
        app.save(update_fields=['status', 'price', 'counter_price'])
        if action == 'done':
            job.status = 'done'
            job.save(update_fields=['status'])
        job.sync_status()

    if action == 'cancel':
        tell(job.posted_by, app, f'{request.user.username} cancelled the request', 'worker-dashboard')
    elif action == 'accept-counter':
        tell(job.posted_by, app, f'{request.user.username} accepted your price', 'worker-dashboard')
    else:
        words = {'confirm': 'Your booking is confirmed',
                 'decline': 'The worker declined your request',
                 'done': 'Your booking is marked as completed'}
        if action == 'decline' and app.offer_price:
            words['decline'] = 'The worker declined your request and your offer'
        if action == 'confirm':
            words['confirm'] = f'Your booking is confirmed. Please pay the 20% advance (৳{app.advance_due.normalize():f})'
        if action in ('confirm', 'done'):
            tell(app.applicant, app, words[action], 'booking-detail', (app.pk,))
        else:
            tell(app.applicant, app, words[action], 'my-applications')
    if after == 'booked':
        messages.success(request, 'Confirmed. The advance is the next step.')
    else:
        messages.success(request, 'Saved.')
    return redirect(back)


# The worker answers a pending request with a message and / or a different price.
@login_required
@require_POST
def counter_offer(request, pk):
    with transaction.atomic():
        app = get_object_or_404(
            Application.objects.select_for_update().select_related('job', 'applicant'),
            pk=pk, job__posted_by=request.user,
        )
        if app.status != 'pending':
            messages.error(request, 'This booking has already changed.')
            return redirect('worker-dashboard')

        reply = request.POST.get('reply', '').strip()[:300]
        text = request.POST.get('price', '').strip()
        price = None
        if text:
            try:
                price = Decimal(text).quantize(Decimal('0.01'))
                if not 0 < price <= Decimal('99999999'):
                    raise InvalidOperation
            except InvalidOperation:
                messages.error(request, 'Write your price as a number above zero.')
                return redirect('worker-dashboard')
        if not reply and price is None:
            messages.error(request, 'Write a message or a new price.')
            return redirect('worker-dashboard')

        app.worker_reply, app.counter_price = reply, price
        app.save(update_fields=['worker_reply', 'counter_price'])

    what = f'offers a new price of ৳{price.normalize():f}' if price is not None else 'replied to your request'
    Notification.send(app.applicant, 'offer', f'{request.user.username} {what}: {app.job.title}.',
                      reverse('booking-detail', args=[app.pk]))
    messages.success(request, 'Your reply was sent to the customer.')
    return redirect('worker-dashboard')


# The customer's page for one booking: price, progress, payments, review.
@login_required
def booking_detail(request, pk):

    app = get_object_or_404(
        Application.objects.select_related('job__posted_by').prefetch_related('payments'),
        pk=pk, applicant=request.user,
    )
    if app.status == 'cart':
        return redirect('booking', pk=app.pk)

    review = getattr(app, 'review', None)          # None until the customer writes one

    # the review form exists only for a finished booking that has no review yet
    form = None
    if app.status == 'completed' and review is None:
        form = BookingReviewForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            new = form.save(commit=False)
            new.application = app
            try:
                with transaction.atomic():
                    new.save()
            except IntegrityError:                  # the button was pressed twice
                messages.info(request, 'You already wrote a review.')
                return redirect('booking-detail', pk=app.pk)
            Notification.send(
                app.job.posted_by, 'review',
                f'{request.user.username} gave you {new.rating} star{"s" if new.rating != 1 else ""} for {app.job.title}.',
                reverse('worker-dashboard'),
            )
            messages.success(request, 'Thank you for your review.')
            return redirect('booking-detail', pk=app.pk)

    steps = [
        ('Request sent', True),
        ('Worker confirmed', app.status in ('booked', 'completed')),
        (f'{Application.ADVANCE_PERCENT}% advance paid', app.advance_paid and app.status in ('booked', 'completed')),
        ('Work done', app.status == 'completed'),
        ('Fully paid', app.is_paid),
        ('Reviewed', review is not None),
    ]
    return render(request, 'jobs/booking_detail.html', {
        'app': app,
        'job': app.job,
        'review': review,
        'form': form,
        'steps': steps,
        'address': DeliveryAddress.objects.filter(user=request.user).first(),
        'payments': app.payments.all(),
        'can_pay_advance': app.status == 'booked' and not app.advance_paid,
        'can_pay_final': app.status == 'completed' and app.balance > 0,
        'advance_left': max(app.advance_due - app.paid_total, Decimal('0')),
        'cash_waiting': app.cash_waiting,
    })


# Add or edit the saved address, then go back to the Booking page.
@login_required
def address_edit(request, pk):

    app = get_object_or_404(Application, pk=pk, applicant=request.user)

    # None the first time, the saved row after that
    address = DeliveryAddress.objects.filter(user=request.user).first()

    if request.method == 'POST':
        form = DeliveryAddressForm(request.POST, instance=address)
        if form.is_valid():
            address = form.save(commit=False)   # build it, do not save yet
            address.user = request.user         # connect it to the user
            address.save()
            messages.success(request, 'Address saved.')
            return redirect('booking', pk=app.pk)
    else:
        form = DeliveryAddressForm(instance=address)

    return render(request, 'jobs/address_form.html', {
        'form': form,
        'application': app,
        'job': app.job,
    })


# Taken services: everything I have booked so far
class MyApplicationsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/my_applications.html'
    context_object_name = 'my_applications'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user)
            .exclude(status='cart')
            .select_related('job__posted_by', 'review')
            .prefetch_related('payments')
            .order_by('-id')
        )

    def get_context_data(self, **kwargs):
        """The sidebar: every list with its number. ?show=due shows one list, no ?show shows all,
        ?show=overview is the customer's dashboard."""
        context = super().get_context_data(**kwargs)
        rows = list(context['my_applications'])
        by_status = lambda status: [a for a in rows if a.status == status]
        context['lists'] = [
            ('All bookings', 'all', 'list', rows),
            ('To pay now', 'due', 'tag', [a for a in rows if a.due_kind]),
            ('Waiting for the worker', 'pending', 'bell', by_status('pending')),
            ('Confirmed', 'booked', 'calendar', by_status('booked')),
            ('Finished', 'completed', 'check', by_status('completed')),
            ('Cancelled', 'cancelled', 'trash', by_status('cancelled')),
        ]
        show = self.request.GET.get('show')
        chosen = next((x for x in context['lists'] if x[1] == show), context['lists'][0])
        context['list_title'], context['show'], _, context['my_applications'] = chosen
        context['to_pay'] = sum(a.due_now for a in rows)
        context['new_chats'] = unread_chats(self.request.user)
        if show == 'overview':
            context['show'], context['list_title'] = show, f'Hello, {self.request.user.username}'
            context['spent'] = sum(a.paid_total for a in rows)
            # what the customer has to do: (booking, icon, text, word of the link)
            todo = [(a, 'tag', f'The worker offers \u09f3{floatformat(a.counter_price, "-2")}', 'Answer')
                    for a in by_status('pending') if a.counter_price]
            todo += [(a, 'check' if a.work_done_at else 'calendar',
                      'The worker says the work is finished' if a.work_done_at else 'The worker asks for a new time',
                      'Answer') for a in rows if a.asks_customer]
            todo += [(a, 'tag', f'\u09f3{floatformat(a.due_now, "-2")} to pay', 'Pay') for a in rows if a.due_kind]
            todo += [(a, 'check', 'Rate this service', 'Rate')
                     for a in by_status('completed') if not a.due_kind and not hasattr(a, 'review')]
            context['todo'] = todo
            context['next_jobs'] = sorted(by_status('booked'),                # old bookings without a time come last
                                          key=lambda a: (a.scheduled_for is None, a.scheduled_for or a.pk))
        return context


# People who applied to ONE of my jobs (only the job's owner can open it)
class JobApplicantsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/job_applicants.html'
    context_object_name = 'applications'

    def get_queryset(self):
        # 404 if the job does not exist or belongs to somebody else
        self.job = get_object_or_404(
            Job, pk=self.kwargs['pk'], posted_by=self.request.user
        )
        return (
            Application.objects
            .filter(job=self.job)
            .exclude(status='cart')
            .select_related('applicant__address')
            .order_by('-date_applied')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['job'] = self.job
        return context
