"""Booking chat (customer and worker) and support chat (any user and our staff).

There is no special chat server. The page asks for new messages every 5 seconds (static/js/chat.js)."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from core.models import Notification
from jobs.models import Application

from .models import ChatMessage

LAST_MESSAGES = 200          # the page shows at most this many
PER_MINUTE = 20              # one person cannot send more than this in a minute


def notify_chat(person, text, link):
    """One line under the bell for each chat, not one for each message: the new one replaces the old one."""
    Notification.objects.filter(user=person, type='chat', link=link).delete()
    Notification.send(person, 'chat', text, link)


def support_staff():
    """Everybody who may answer support chats: the main admin and the Staff group."""
    may_answer = Q(groups__permissions__codename='add_chatmessage') | Q(user_permissions__codename='add_chatmessage')
    return get_user_model().objects.filter(
        Q(is_superuser=True) | Q(is_staff=True) & may_answer, is_active=True).distinct()


def run_chat(request, owner, is_open, tell, template, context):
    """The shared part of both chats: save a new message, or show the messages.

    owner    {'booking': app} or {'member': user}: which chat this is
    is_open  False = read only
    tell     list of (person, notification text, link) for the other side
    ?part=1  chat.js asks for the messages only, not for the whole page"""
    part = 'part' in request.GET
    status = 200

    if request.method == 'POST':
        text = request.POST.get('text', '').strip()[:ChatMessage.MAX_LENGTH]
        minute_ago = timezone.now() - timedelta(minutes=1)
        if not is_open:
            problem = 'This chat is closed.'
        elif not text:
            problem = 'Write a message first.'
        elif ChatMessage.objects.filter(sender=request.user, created_at__gt=minute_ago).count() >= PER_MINUTE:
            problem = 'Too many messages. Please wait a minute.'
        else:
            problem = ''
            ChatMessage.objects.create(sender=request.user, text=text, **owner)
            for person, words, link in tell:
                notify_chat(person, words, link)
        if not part:                                 # the browser has no JavaScript: a normal form
            if problem:
                messages.error(request, problem)
            return redirect(request.path)
        context['problem'] = problem
        status = 400 if problem else 200

    # reading the chat also clears its line under the bell
    Notification.objects.filter(
        user=request.user, type='chat', link=request.path, read_at__isnull=True).update(read_at=timezone.now())

    rows = list(ChatMessage.objects.filter(**owner).select_related('sender').order_by('-id')[:LAST_MESSAGES])
    rows.reverse()                                   # oldest on top
    member = owner.get('member')
    for row in rows:
        row.name = row.sender.username if row.sender else 'Deleted account'
        row.mine = row.sender_id == request.user.pk
        if member and row.sender_id != member.pk:    # a message of our staff
            if request.user == member:
                row.name = 'Support'                 # the user does not see which staff member wrote it
            else:
                row.mine = True                      # for the staff, a colleague's answer is "our side"

    context.update({'rows': rows, 'is_open': is_open, 'max_length': ChatMessage.MAX_LENGTH})
    return render(request, 'chat/_messages.html' if part else template, context, status=status)


# The customer and the worker of ONE booking.
# Open from the request ("pending") until the work is done, so they can agree on the time, the price
# and a cash advance. A finished or cancelled booking can only be read.
@login_required
@require_http_methods(['GET', 'POST'])
def booking_chat(request, pk):
    app = get_object_or_404(
        Application.objects.select_related('job__posted_by', 'applicant'),
        Q(applicant=request.user) | Q(job__posted_by=request.user),      # anybody else gets 404
        pk=pk, status__in=('pending', 'booked', 'completed', 'cancelled'),
    )
    is_customer = app.applicant_id == request.user.pk
    other = app.job.posted_by if is_customer else app.applicant
    return run_chat(
        request, {'booking': app}, app.status in ('pending', 'booked'),
        [(other, f'New message from {request.user.username} about {app.job.title}.', request.path)],
        'chat/chat.html',
        {'app': app, 'title': f'Chat with {other.username}', 'subtitle': app.job.title,
         'back': reverse('booking-detail', args=[app.pk]) if is_customer else f"{reverse('worker-dashboard')}#{app.status}"},
    )


# Any customer or worker and our staff. It is always open.
@login_required
@require_http_methods(['GET', 'POST'])
def support_chat(request):
    if request.user.is_staff:                        # staff answer from the admin panel
        return redirect('panel:support_list')
    link = reverse('panel:support_chat', args=[request.user.pk])
    return run_chat(
        request, {'member': request.user}, True,
        [(person, f'{request.user.username} wrote to support.', link) for person in support_staff()],
        'chat/chat.html',
        {'title': 'Chat with our staff', 'subtitle': 'Ask about a booking, a payment or your account.'},
    )
