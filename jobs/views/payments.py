"""Pay online (SSLCommerz) or in cash, and the invoice."""
import uuid
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core.models import AuditLog, Notification

from ..models import Application, DeliveryAddress, Payment
from .changes import tell_staff_about_money


# Printable invoice: only the customer and the worker of an accepted booking.
@login_required
def invoice(request, pk):
    app = get_object_or_404(
        Application.objects.select_related('job__posted_by', 'applicant').prefetch_related('payments'),
        Q(applicant=request.user) | Q(job__posted_by=request.user),
        pk=pk, status__in=('booked', 'completed'),
    )
    return render(request, 'jobs/invoice.html', {
        'app': app,
        'job': app.job,
        'address': DeliveryAddress.objects.filter(user=app.applicant).first(),
        'payments': [p for p in app.payments.all() if p.status == 'paid'],
    })


# ---------------------------------------------------------------------------
# Online payment with SSLCommerz (sandbox = test money).
#
# WHEN does the customer pay?  After the worker has confirmed the booking
# (status "booked"). That way nobody ever has to be refunded for a declined request.
#
# The flow, in 4 steps:
#   1. On "My Taken Services" the customer presses "Pay now". pay_booking() saves a Payment row
#      (status pending), asks SSLCommerz for a payment page and sends the customer there.
#   2. The customer pays on the SSLCommerz page (it is not our page).
#   3. SSLCommerz sends the customer's browser back to payment_success / payment_fail /
#      payment_cancel on our site.
#   4. payment_success() does NOT believe the browser. It asks SSLCommerz directly
#      "is this payment really valid, and is the amount right?" and only then marks it paid.
# ---------------------------------------------------------------------------
def sslcommerz_urls():
    # the sandbox and the real (live) server have different addresses
    host = 'sandbox.sslcommerz.com' if settings.SSLCOMMERZ_SANDBOX else 'securepay.sslcommerz.com'
    return (
        f'https://{host}/gwprocess/v4/api.php',
        f'https://{host}/validator/api/validationserverAPI.php',
    )


@login_required
@require_POST
def pay_booking(request, pk, kind):

    # only the customer who made the booking can pay for it
    app = get_object_or_404(
        Application.objects.select_related('job').prefetch_related('payments'),
        pk=pk, applicant=request.user,
    )
    back = redirect('booking-detail', pk=app.pk)

    if kind == 'advance':
        if app.status != 'booked':
            messages.error(request, 'You can pay the advance after the worker has confirmed the booking.')
            return back
        if app.advance_paid:
            messages.info(request, 'The advance is already paid.')
            return back
        amount = app.advance_due - app.paid_total
    elif kind == 'final':
        if app.status != 'completed':
            messages.error(request, 'You can pay the rest after the worker has finished the work.')
            return back
        if app.balance <= 0:
            messages.info(request, 'This booking is already fully paid.')
            return back
        amount = app.balance
    else:
        raise Http404

    # CASH: nothing is paid online. We save a waiting row and tell the worker.
    # It counts as paid only when the worker presses "Cash received" (cash_received below).
    if request.POST.get('method') == 'cash':
        _, created = Payment.objects.get_or_create(
            application=app, kind=kind, method='cash', status='pending',
            defaults={'amount': amount, 'tran_id': f'CASH{app.pk}-{uuid.uuid4().hex[:12]}'},
        )
        if created:                                   # a second click tells nobody again
            Notification.send(
                app.job.posted_by, 'payment',
                f'{request.user.username} will pay ৳{amount.normalize():f} in cash for {app.job.title}. '
                'Press "Cash received" when you have the money.',
                reverse('worker-dashboard'),
            )
        messages.success(request, f'Give ৳{amount.normalize():f} to the worker. It counts when the worker confirms it.')
        return back

    if not settings.SSLCOMMERZ_STORE_ID or not settings.SSLCOMMERZ_STORE_PASSWORD:
        messages.error(request, 'Online payment is not set up yet.')
        return back

    address = DeliveryAddress.objects.filter(user=request.user).first()

    # our own number for this try. The random part makes it impossible to guess.
    payment = Payment.objects.create(
        application=app,
        kind=kind,
        tran_id=f'OJB{app.pk}-{uuid.uuid4().hex[:12]}',
        amount=amount,
    )

    session_url, _ = sslcommerz_urls()
    data = {
        'store_id': settings.SSLCOMMERZ_STORE_ID,
        'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
        'total_amount': str(payment.amount),
        'currency': 'BDT',
        'tran_id': payment.tran_id,
        # where SSLCommerz sends the customer's browser back to
        'success_url': request.build_absolute_uri(reverse('payment-success')),
        'fail_url': request.build_absolute_uri(reverse('payment-fail')),
        'cancel_url': request.build_absolute_uri(reverse('payment-cancel')),
        'cus_name': (address.full_name if address else request.user.username)[:50],
        # SSLCommerz refuses an email longer than 50 characters
        'cus_email': request.user.email if 0 < len(request.user.email) <= 50 else 'customer@example.com',
        'cus_add1': (address.address[:50] if address else '') or 'Dhaka',
        'cus_city': address.city if address else 'Dhaka',
        'cus_postcode': '1000',
        'cus_country': 'Bangladesh',
        'cus_phone': address.phone if address else '01700000000',
        'shipping_method': 'NO',
        'product_name': (app.job.title[:80] + (' - advance' if kind == 'advance' else ' - balance')),
        'product_category': 'Service',
        'product_profile': 'general',
    }

    try:
        reply = requests.post(session_url, data=data, timeout=20).json()
    except (requests.RequestException, ValueError):
        reply = {}

    if reply.get('status') == 'SUCCESS' and reply.get('GatewayPageURL'):
        return redirect(reply['GatewayPageURL'])

    payment.status = 'failed'
    payment.save(update_fields=['status'])
    messages.error(request, 'The payment page could not be opened. Please try again in a moment.')
    return back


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


# csrf_exempt: the browser comes back from ANOTHER website (SSLCommerz), so it cannot
# carry our CSRF token. That is safe here because this view changes nothing before it
# has asked SSLCommerz to confirm the payment.
@csrf_exempt
def payment_success(request):

    if request.method != 'POST':
        return redirect('my-applications')

    payment = (
        Payment.objects.select_related('application__job__posted_by', 'application__applicant')
        .filter(tran_id=request.POST.get('tran_id', '')).first()
    )
    if payment is None:
        messages.error(request, 'We could not find this payment.')
        return redirect('my-applications')

    app = payment.application

    # the page was reloaded or the browser sent it twice: do nothing a second time
    back = redirect('booking-detail', pk=app.pk)
    if payment.status == 'paid':
        return back

    # ask SSLCommerz directly. The data from the browser is NOT trusted.
    _, check_url = sslcommerz_urls()
    try:
        result = requests.get(check_url, params={
            'val_id': request.POST.get('val_id', ''),
            'store_id': settings.SSLCOMMERZ_STORE_ID,
            'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
            'format': 'json',
        }, timeout=20).json()
    except (requests.RequestException, ValueError):
        messages.error(request, 'We could not confirm your payment right now. If money was taken, contact support with this number: ' + payment.tran_id)
        return back

    try:
        paid_amount = Decimal(str(result.get('amount', '0')))
    except InvalidOperation:
        paid_amount = Decimal('0')

    good = (
        result.get('status') in ('VALID', 'VALIDATED')
        and result.get('tran_id') == payment.tran_id          # the same payment we started
        and paid_amount == payment.amount                     # nobody paid less
        and result.get('currency_type', 'BDT') == 'BDT'
    )
    if not good:
        payment.status = 'failed'
        payment.save(update_fields=['status'])
        messages.error(request, 'The payment could not be confirmed, so it was not counted.')
        return back

    payment.status = 'paid'
    payment.paid_at = timezone.now()
    payment.val_id = result.get('val_id', '')
    payment.bank_tran_id = result.get('bank_tran_id', '')
    payment.card_type = result.get('card_type', '')
    payment.save()
    # the customer first said "cash" and then paid online: the waiting cash row is not needed any more
    app.payments.filter(kind=payment.kind, method='cash', status='pending').update(status='cancelled')

    what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
    amount = f'৳{payment.amount.normalize():f}'
    part = 'the 20% advance' if payment.kind == 'advance' else 'the rest'
    Notification.send(
        app.job.posted_by, 'payment',
        f'{app.applicant.username} paid {amount} ({part}) for {what}.',
        reverse('worker-dashboard'),
    )
    Notification.send(
        app.applicant, 'payment',
        f'Payment received: {amount} ({part}) for {what}.',
        reverse('booking-detail', args=[app.pk]),
    )
    app.refresh_from_db(fields=['status'])
    if app.status == 'cancelled':                     # cancelled while the customer was on the payment page
        tell_staff_about_money(app)
    messages.success(request, 'Payment received. Thank you!')
    return back


@csrf_exempt
def payment_fail(request):
    return payment_ended(request, 'failed', 'The payment failed. You were not charged. You can try again.')


@csrf_exempt
def payment_cancel(request):
    return payment_ended(request, 'cancelled', 'You cancelled the payment.')


def payment_ended(request, new_status, text):
    payment = None
    if request.method == 'POST':
        payment = Payment.objects.filter(tran_id=request.POST.get('tran_id', '')).first()
        # only a payment that is still waiting can become failed or cancelled
        if payment and payment.status == 'pending':
            payment.status = new_status
            payment.save(update_fields=['status'])
    messages.error(request, text)
    if payment:
        return redirect('booking-detail', pk=payment.application_id)
    return redirect('my-applications')
