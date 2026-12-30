from django.urls import reverse

from core.models import Notification

from .models import Job
from .test_verification import Base
from .tests import pdf, verify


class ServiceReviewTests(Base):

    def setUp(self):
        verify(self.worker, self.plumbing, self.electric)
        self.client.force_login(self.worker)

    def test_new_service_is_hidden_until_a_reviewer_approves(self):
        self.post(self.plumbing)
        job = Job.objects.get()
        self.assertNotIn(job, Job.objects.visible())
        self.assertTrue(Notification.objects.filter(user=self.rev, message__contains='service').exists())
        url = reverse('panel:service_review', args=[job.pk])
        self.client.post(url, {'action': 'approve'})           # the worker cannot approve
        self.assertNotIn(job, Job.objects.visible())
        self.client.force_login(self.rev)
        self.client.post(url, {'action': 'approve'})
        self.assertIn(job, Job.objects.visible())

    def test_changing_the_category_needs_a_new_review_but_price_does_not(self):
        job = self.job('Tap', self.plumbing)
        url = reverse('job-update', args=[job.pk])
        data = {'title': 'Tap', 'c_name': 'Self', 'location': 'Dhaka', 'salary': '200',
                'description': 'd', 'categories': [self.plumbing.pk]}
        job.c_name = 'Self'
        job.save()
        self.client.post(url, data)
        self.assertIn(job, Job.objects.visible())
        self.client.post(url, {**data, 'categories': [self.electric.pk]})
        self.assertNotIn(job, Job.objects.visible())

    def test_send_and_add_another_keeps_the_category(self):
        response = self.client.post(reverse('skill-add'), {
            'title': 'Second', 'category': self.plumbing.pk, 'details': '', 'document': pdf(),
            'add_another': ''})
        self.assertEqual(response.url, f"{reverse('skill-add')}?category={self.plumbing.pk}")
        