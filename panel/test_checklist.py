from django.urls import reverse

from core.models import Notification
from jobs.models import Category, SkillDocument, SkillReview
from jobs.tests import PrivateFilesMixin, pdf

from .tests import TICKS, PanelBase, User


class ChecklistTests(PrivateFilesMixin, PanelBase):
    """The reviewer's checklist, "ask for more" and the history."""

    def setUp(self):
        super().setUp()
        self.worker = User.objects.create_user('work1', password='pw12345!', role='worker')
        self.doc = SkillDocument.objects.create(worker=self.worker, title='Cert', document=pdf(),
                                                category=Category.objects.first())
        self.client.force_login(self.rev)

    def decide(self, **data):
        self.client.post(reverse('panel:skill_review', args=[self.doc.pk]), data)
        self.doc.refresh_from_db()
        return self.doc.status

    def test_approve_needs_every_tick(self):
        for name in TICKS:
            some = {k: v for k, v in TICKS.items() if k != name}
            self.assertEqual(self.decide(action='approve', **some), 'pending')
        self.assertFalse(SkillReview.objects.exists())
        self.assertEqual(self.decide(action='approve', **TICKS), 'approved')

    def test_ask_for_more_then_the_worker_sends_again(self):
        self.assertEqual(self.decide(action='more_info'), 'pending')              # a message is needed
        self.assertEqual(self.decide(action='more_info', reason='Send page 2'), 'more_info')
        self.assertFalse(User.objects.get(pk=self.worker.pk).is_verified)
        self.assertIn('Send page 2', Notification.objects.get(user=self.worker).message)

        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('skill-list')), 'Send page 2')
        edit = reverse('skill-edit', args=[self.doc.pk])
        self.assertEqual(self.client.get(edit).status_code, 200)
        self.client.post(edit, {'title': 'Cert', 'category': self.doc.category_id, 'details': 'page 2 added',
                                'document': pdf()})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('pending', ''))

    def test_history_keeps_every_decision(self):
        self.decide(action='reject', reason='Blurry', file_readable='on')
        self.decide(action='approve', **TICKS)
        last, first = SkillReview.objects.all()
        self.assertEqual((first.decision, first.note, first.reviewer), ('rejected', 'Blurry', self.rev))
        self.assertEqual(len(first.not_ticked), 2)
        self.assertEqual((last.decision, last.not_ticked), ('approved', []))
        page = self.client.get(reverse('panel:skill_detail', args=[self.doc.pk]))
        self.assertContains(page, 'Blurry')
        self.assertContains(page, 'Not ticked')
