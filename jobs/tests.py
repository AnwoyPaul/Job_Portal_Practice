from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Category, Job

User = get_user_model()
PW = 'pw12345!x'


class CategoryTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@x.com', PW, role='admin')
        self.worker = User.objects.create_user('rahim', password=PW, role='worker')
        self.customer = User.objects.create_user('karim', password=PW, role='customer')
        self.home = Category.objects.get(slug='home')
        self.elec = Category.objects.get(slug='electrical')
        self.mech = Category.objects.create(name='Mechanical', slug='mechanical')

    def post_job(self, **extra):
        data = {'title': 'Fan repair', 'c_name': '', 'location': 'Dhaka',
                'salary': '300', 'description': 'Fix ceiling fans'}
        data.update(extra)
        self.client.login(username='rahim', password=PW)
        return self.client.post(reverse('job-create'), data)

    def test_one_job_many_categories(self):
        r = self.post_job(categories=[self.home.pk, self.mech.pk])
        self.assertEqual(r.status_code, 302)
        job = Job.objects.get()
        self.assertEqual(set(job.categories.values_list('slug', flat=True)), {'home', 'mechanical'})

    def test_at_least_one_category_is_required(self):
        r = self.post_job()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Job.objects.count(), 0)

    def test_filter_shows_job_in_each_of_its_categories_once(self):
        job = Job.objects.create(title='Fan repair', description='d', location='Dhaka',
                                 salary=1, posted_by=self.worker)
        job.categories.set([self.home, self.mech])
        other = Job.objects.create(title='Wiring', description='d', location='Dhaka',
                                   salary=1, posted_by=self.worker)
        other.categories.set([self.elec])
        for slug in ('home', 'mechanical'):
            jobs = list(self.client.get(reverse('job-list') + f'?category={slug}').context['all_jobs'])
            self.assertEqual(jobs, [job])
        jobs = list(self.client.get(reverse('job-list')).context['all_jobs'])
        self.assertEqual(len(jobs), 2)

    def test_search_finds_category_name_without_duplicates(self):
        job = Job.objects.create(title='Fan repair', description='d', location='Dhaka',
                                 salary=1, posted_by=self.worker)
        job.categories.set([self.home, self.mech])
        jobs = list(self.client.get(reverse('job-list') + '?q=mech').context['all_jobs'])
        self.assertEqual(jobs, [job])
        self.assertEqual(len(self.client.get(reverse('job-list') + '?q=a').context['all_jobs']), 1)

    def test_cards_show_every_category(self):
        job = Job.objects.create(title='Fan repair', description='d', location='Dhaka',
                                 salary=1, posted_by=self.worker)
        job.categories.set([self.home, self.mech])
        html = self.client.get(reverse('job-list')).content.decode()
        self.assertIn('Home Services', html)
        self.assertIn('Mechanical', html)
        self.assertEqual(self.client.get(reverse('job-details', args=[job.pk])).status_code, 200)

    def test_inactive_category_is_hidden(self):
        self.mech.is_active = False
        self.mech.save()
        self.client.login(username='rahim', password=PW)
        html = self.client.get(reverse('job-create')).content.decode()
        self.assertNotIn('Mechanical', html)
        self.assertNotIn('?category=mechanical', self.client.get(reverse('job-list')).content.decode())

    def test_only_admin_manages_categories(self):
        self.client.login(username='boss', password=PW)
        r = self.client.post('/admin/jobs/category/add/', {'name': 'Gardening', 'slug': 'gardening', 'is_active': 'on'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Category.objects.filter(slug='gardening').exists())
        self.assertEqual(self.client.get('/admin/jobs/job/').status_code, 200)
        self.client.logout()
        for name in ('rahim', 'karim'):
            self.client.login(username=name, password=PW)
            self.assertEqual(self.client.get('/admin/jobs/category/add/').status_code, 302)
            self.client.logout()