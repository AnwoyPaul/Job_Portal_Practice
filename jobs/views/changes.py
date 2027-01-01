"""Changes to a CONFIRMED booking: another time, cancel, and "is the work really finished?"."""
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from core.models import AuditLog, Notification

from ..models import Application, Job
from .bookings import schedule_problem


# action: who may do it
CHANGES = {
    'cancel': ('customer', 'worker'),
    'new-time': ('customer', 'worker'),        # ask for another time. The old time stays until the other side accepts
    'accept-time': ('customer', 'worker'),
    'keep-time': ('customer', 'worker'),       # say no to the new time, or take my own question back
    'work-ok': ('customer',),                  # "yes, the work is finished"
    'work-not-ok': ('customer',),
}


def nice_time(when):
    return date_format(timezone.localtime(when), 'j M Y, g:i A')


def tell_staff_about_money(app):
    """The site cannot send money back by itself, so our staff must look at it."""
    from chat.views import support_staff       # imported here: the chat app also uses the jobs app
    for person in support_staff():
        Notification.send(
            person, 'payment',
            f'Booking {app.pk} ({app.job.title}) is cancelled, but {app.applicant.username} already paid '
            f'৳{app.paid_total.normalize():f}. Please contact both sides.',
            reverse('panel:support_chat', args=[app.applicant_id]),
        )


@login_required
@require_POST
def booking_change(request, pk, action):
    if action not in CHANGES:
        raise Http404
    me = request.user
    app = get_object_or_404(
        Application.objects.filter(Q(applicant=me) | Q(job__posted_by=me)), pk=pk)      # anybody else gets 404
    side = 'customer' if app.applicant_id == me.pk else 'worker'
    if side not in CHANGES[action]:
        raise Http404
    back = redirect('booking-detail', pk=pk) if side == 'customer' else redirect('worker-dashboard')

    with transaction.atomic():
        # the same order of locks everywhere: service, worker, booking
        job = Job.objects.select_for_update().get(pk=app.job_id)
        get_user_model().objects.select_for_update(no_key=True).get(pk=job.posted_by_id)
        app = Application.objects.select_for_update().get(pk=pk)

        problem, news, saved = '', '', 'Saved.'
        if app.status != 'booked' or app.work_done_at and not action.startswith('work-'):
            problem = 'This booking has already changed.'

        elif action == 'cancel':
            reason = request.POST.get('reason', '').strip()[:300]
            if not reason:
                problem = 'Write a short reason for cancelling.'
            else:
                app.status, app.cancelled_by, app.cancel_reason = 'cancelled', side, reason
                app.new_time, app.new_time_by = None, ''
                app.payments.filter(method='cash', status='pending').update(status='cancelled')
                AuditLog.objects.create(actor=me, action='booking.cancelled', entity='Application',
                                        entity_id=app.pk, details=f'{side}: {reason}')
                news = f'cancelled the booking. Reason: {reason}'
                saved = 'The booking is cancelled.'

        elif action == 'new-time':
            try:
                when = forms.DateTimeField().clean(request.POST.get('scheduled_for', ''))
                problem = schedule_problem(job.posted_by, when, skip=app.pk)
            except forms.ValidationError:
                problem = 'Choose the new date and time.'
            if not problem and when == app.scheduled_for:
                problem = 'This is already the time of the booking.'
            if not problem:
                app.new_time, app.new_time_by = when, side
                news = f'asks to move the booking to {nice_time(when)}'
                saved = 'Sent. The old time stays until the other side accepts.'

        elif action == 'accept-time':
            # the page also sends the time it showed: if it changed meanwhile, nothing is accepted by accident
            shown = request.POST.get('time', '')
            if not app.new_time or app.new_time_by == side or shown != str(int(app.new_time.timestamp())):
                problem = 'This question has changed. Please look at it again.'
            else:
                problem = schedule_problem(job.posted_by, app.new_time, skip=app.pk)
            if not problem:
                app.scheduled_for = app.new_time
                app.new_time, app.new_time_by = None, ''
                news = f'accepted the new time, {nice_time(app.scheduled_for)}'
                saved = f'The new time is {nice_time(app.scheduled_for)}.'

        elif action == 'keep-time':
            if not app.new_time:
                problem = 'This question has changed. Please look at it again.'
            else:
                mine = app.new_time_by == side
                app.new_time, app.new_time_by = None, ''
                news = 'took back the question about a new time' if mine else 'wants to keep the old time'
                saved = 'The old time stays.'

        elif not app.work_done_at:                          # work-ok / work-not-ok
            problem = 'The worker has not finished yet.'
        elif action == 'work-ok':
            app.status = 'completed'
            job.status = 'done'
            job.save(update_fields=['status'])
            news = 'confirmed that the work is finished'
            saved = 'Thank you. The work is finished, you can pay the rest now.' if app.balance else 'Thank you. The work is finished.'
        else:
            app.work_done_at = None
            news = 'says the work is not finished yet. Please talk in the chat'
            saved = 'We told the worker. Use the chat to explain what is missing.'

        if problem:
            messages.error(request, problem)
            return back
        app.save(update_fields=['status', 'scheduled_for', 'new_time', 'new_time_by', 'work_done_at',
                                'cancelled_by', 'cancel_reason'])
        job.sync_status()                                   # a cancelled booking opens the service again

        other = job.posted_by if side == 'customer' else app.applicant
        link = reverse('worker-dashboard') if side == 'customer' else reverse('booking-detail', args=[app.pk])
        Notification.send(other, 'booking', f'{app.job.title}: {me.username} {news}.', link)
        if action == 'cancel' and app.paid_total:
            tell_staff_about_money(app)
            saved += ' Money was already paid, so our staff will contact both of you about it.'

    messages.success(request, saved)
    return back
