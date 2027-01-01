"""Skill documents of a worker, and the two views that give out private files."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView, UpdateView

from core.models import Notification

from ..forms import SkillDocumentForm, skill_formset
from ..models import Category, SkillDocument, Userinfo
from .common import can_see_worker, reviewers, worker_desk


# a worker may keep at most this many skill documents
MAX_SKILL_DOCS = 10


def notify_reviewers(skill, resent=False):
    """Tell every admin and Skill Reviewer that a document is waiting."""
    verb = 'sent again' if resent else 'added'
    for person in reviewers(skill.worker_id):
        Notification.send(
            person, 'verification',
            f'{skill.worker.username} {verb} a skill document for review: "{skill.title}".',
            reverse('panel:skill_detail', args=[skill.pk]),
        )


# ------------------------------------------------------------------ skill documents
# A worker keeps SEVERAL proofs of skill (certificates, licences) on their own page.
# A Skill Reviewer approves or rejects each one in the admin panel.
class SkillWorkerMixin(LoginRequiredMixin, UserPassesTestMixin):

    def test_func(self):
        return self.request.user.role == 'worker'


# My skill documents, with the status of each one
class SkillListView(SkillWorkerMixin, ListView):

    template_name = 'jobs/skill_list.html'
    context_object_name = 'skills'

    def get_queryset(self):
        # only MY documents, grouped by kind of work
        return (SkillDocument.objects.filter(worker=self.request.user)
                .select_related('category').order_by('category__name', '-id'))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(worker_desk(self.request.user))                # the sidebar
        context['is_verified'] = self.request.user.is_verified
        context['can_add'] = len(context['skills']) < MAX_SKILL_DOCS
        context['unused'] = Category.objects.filter(is_active=True).exclude(
            pk__in=[s.category_id for s in context['skills'] if s.category_id])
        return context


# Add one or several documents on ONE page. Each one starts as "pending".
# The page shows one row; the worker presses "Add another document" for more rows
# (up to the limit of 10 documents in total) and sends them all with ONE button.
class SkillCreateView(SkillWorkerMixin, View):

    template_name = 'jobs/skill_add.html'

    def dispatch(self, request, *args, **kwargs):
        # stop a worker who already has the maximum (the page is not even shown)
        if request.user.is_authenticated and request.user.role == 'worker':
            self.slots = MAX_SKILL_DOCS - SkillDocument.objects.filter(worker=request.user).count()
            if self.slots <= 0:
                messages.error(request, f'You can keep up to {MAX_SKILL_DOCS} skill documents. Delete one first.')
                return redirect('skill-list')
        return super().dispatch(request, *args, **kwargs)

    def page(self, request, formset):
        return render(request, self.template_name, {
            'formset': formset,
            'slots': self.slots,
            'max_docs': MAX_SKILL_DOCS,
            'categories': Category.objects.filter(is_active=True),
            'chosen': request.POST.get('category') or request.GET.get('category', ''),
        })

    def get(self, request):
        # "Add another" on one kind of work preselects it
        chosen = request.GET.get('category', '')
        initial = [{'category': chosen}] if chosen.isdigit() else []
        FormSet = skill_formset(self.slots)
        return self.page(request, FormSet(queryset=SkillDocument.objects.none(), initial=initial))

    def post(self, request):
        FormSet = skill_formset(self.slots)
        data = request.POST.copy()
        category = data.get('category', '')
        if category:                                  # chosen once, used by every filled row
            for i in range(self.slots):
                row = f'form-{i}-'
                if data.get(row + 'title') or data.get(row + 'details') or request.FILES.get(row + 'document'):
                    data[row + 'category'] = category
        formset = FormSet(data, request.FILES, queryset=SkillDocument.objects.none())

        if not formset.is_valid():
            return self.page(request, formset)

        # only the rows the worker really filled in (an untouched row is ignored)
        documents = formset.save(commit=False)
        if not documents:
            messages.error(request, 'Fill in at least one document.')
            return self.page(request, FormSet(queryset=SkillDocument.objects.none()))

        for document in documents:
            document.worker = request.user          # the status stays "pending" (the default)
            document.save()
            notify_reviewers(document)

        if len(documents) == 1:
            messages.success(request, 'Document sent for review.')
        else:
            messages.success(request, f'{len(documents)} documents sent for review.')
        return redirect('skill-list')


# Fix a document that is not approved yet and send it again. An approved one cannot be edited.
class SkillUpdateView(SkillWorkerMixin, UpdateView):

    model = SkillDocument
    form_class = SkillDocumentForm
    template_name = 'jobs/skill_form.html'
    success_url = reverse_lazy('skill-list')

    def get_queryset(self):
        return SkillDocument.objects.filter(
            worker=self.request.user, status__in=('pending', 'more_info', 'rejected')
        )

    def form_valid(self, form):
        old_file = SkillDocument.objects.get(pk=self.object.pk).document

        # it must be checked again
        form.instance.status = 'pending'
        form.instance.reject_reason = ''
        form.instance.reviewed_by = None
        form.instance.reviewed_at = None

        response = super().form_valid(form)

        if 'document' in form.changed_data:
            old_file.delete(save=False)                # remove the replaced file from the disk
        notify_reviewers(self.object, resent=True)
        messages.success(self.request, 'Document sent for review again.')
        return response


class SkillDeleteView(SkillWorkerMixin, DeleteView):

    model = SkillDocument
    template_name = 'jobs/skill_delete.html'
    success_url = reverse_lazy('skill-list')

    def get_queryset(self):
        return SkillDocument.objects.filter(worker=self.request.user)

    def form_valid(self, form):
        self.object.document.delete(save=False)        # remove the file too
        messages.success(self.request, 'Document deleted.')
        return super().form_valid(form)


# The file itself. It is in a private folder, so ONLY this view can give it out:
# to the owner, to staff who may view skill documents, and (approved ones only)
# to users who may see the worker's profile.
@login_required
def skill_file(request, pk):

    skill = get_object_or_404(SkillDocument, pk=pk)

    allowed = (
        skill.worker_id == request.user.pk
        or request.user.has_perm('jobs.view_skilldocument')
        or (skill.status == 'approved' and skill.category_id
            and can_see_worker(request.user, skill.worker))
    )
    if not allowed:
        raise Http404                                  # nobody else learns that it exists

    try:
        return FileResponse(skill.document.open('rb'))
    except FileNotFoundError:
        raise Http404


# The NID: only the worker who owns it and staff who may view worker documents.
@login_required
def nid_file(request, pk):

    info = get_object_or_404(Userinfo.objects.select_related('users'), pk=pk)

    if info.users_id != request.user.pk:
        if not request.user.has_perm('jobs.view_userinfo'):
            raise Http404
        if info.users.is_superuser and not request.user.is_superuser:
            raise Http404

    if not info.nid_document:
        raise Http404

    try:
        return FileResponse(info.nid_document.open('rb'))
    except FileNotFoundError:
        raise Http404
