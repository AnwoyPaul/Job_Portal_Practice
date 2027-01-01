import io
import tempfile
from unittest import mock

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Application, Category, DeliveryAddress, Job, SkillDocument

User = get_user_model()
PW = 'pw12345!x'


class PrivateFilesMixin:
    """Skill documents go to a private folder. In tests that folder is a temporary one."""

    @classmethod
    def setUpClass(cls):
        field = SkillDocument._meta.get_field('document')
        patcher = mock.patch.object(field, 'storage', FileSystemStorage(location=tempfile.mkdtemp()))
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()


def pdf(name='certificate.pdf', body=b'%PDF-1.4 test'):
    return SimpleUploadedFile(name, body, content_type='application/pdf')


def png(name='certificate.png'):
    buffer = io.BytesIO()
    Image.new('RGB', (30, 20), 'steelblue').save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


def skill_data(*rows):
    """The POST data of the "add skill documents" page: one dict per document row."""
    data = {'form-TOTAL_FORMS': len(rows), 'form-INITIAL_FORMS': 0,
            'form-MIN_NUM_FORMS': 0, 'form-MAX_NUM_FORMS': 1000}
    for number, row in enumerate(rows):
        for name, value in row.items():
            data[f'form-{number}-{name}'] = value
    return data


def verify(worker, *categories):
    """Give the worker an approved document for these categories (none given = all)."""
    for category in categories or Category.objects.all():
        SkillDocument.objects.create(worker=worker, title=f'Proof {category.name}', category=category,
                                     status='approved', document='skill_documents/proof.pdf')


class CategoryTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@x.com', PW, role='admin')
        self.worker = User.objects.create_user('rahim', password=PW, role='worker')
        self.customer = User.objects.create_user('karim', password=PW, role='customer')
        self.home = Category.objects.get(slug='home')
        self.elec = Category.objects.get(slug='electrical')
        self.mech = Category.objects.create(name='Mechanical', slug='mechanical')
        verify(self.worker)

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

class OddJobPagesTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.worker = User.objects.create_user('w1', password='pw12345!', role='worker')
        cls.plumbing = Category.objects.create(name='Plumbing X', slug='plumbing-x')
        cls.electric = Category.objects.create(name='Electrical X', slug='electrical-x')
        verify(cls.worker)

        def make(title, price, category):
            job = Job.objects.create(
                title=title, description='d', location='Dhaka',
                salary=price, posted_by=cls.worker,
            )
            job.categories.add(category)
            return job

        cls.tap = make('Tap fix', 300, cls.plumbing)
        cls.pipe = make('Pipe repair', 100, cls.plumbing)
        cls.wire = make('Wiring', 200, cls.electric)

    def test_home_page_shows_new_name_and_latest_services(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'ODDjob')
        self.assertContains(response, 'Tap fix')
        self.assertNotContains(response, 'ShebaGo')

    def test_browse_sorts_by_price(self):
        response = self.client.get(reverse('job-list'), {'sort': 'low'})
        self.assertEqual([j.title for j in response.context['all_jobs']],
                         ['Pipe repair', 'Wiring', 'Tap fix'])
        response = self.client.get(reverse('job-list'), {'sort': 'high'})
        self.assertEqual(response.context['all_jobs'][0].title, 'Tap fix')

    def test_unknown_sort_is_ignored(self):
        response = self.client.get(reverse('job-list'), {'sort': 'nonsense'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['all_jobs']), 3)

    def test_sidebar_shows_category_counts(self):
        response = self.client.get(reverse('job-list'))
        counts = {c.slug: c.job_count for c in response.context['nav_categories']}
        self.assertEqual(counts['plumbing-x'], 2)
        self.assertEqual(counts['electrical-x'], 1)

    def test_details_page_lists_similar_services_only(self):
        response = self.client.get(reverse('job-details', args=[self.tap.pk]))
        similar = list(response.context['similar_jobs'])
        self.assertEqual(similar, [self.pipe])          # same category, not itself, not wiring
        self.assertContains(response, 'Similar services')

    def test_details_page_category_dropdown_lists_every_category(self):
        response = self.client.get(reverse('job-details', args=[self.tap.pk]))
        self.assertContains(response, 'Electrical X')
        self.assertContains(response, '?category=electrical-x')


class PostServiceWizardTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.worker = User.objects.create_user('wiz', password='pw12345!', role='worker')
        cls.category = Category.objects.create(name='Wizard cat', slug='wizard-cat')
        verify(cls.worker)

    def data(self, **extra):
        data = {'title': 'Tap fix', 'c_name': '', 'location': 'Dhaka',
                'salary': '250', 'description': 'I fix taps.',
                'categories': [self.category.pk]}
        data.update(extra)
        return data

    def test_page_has_all_seven_steps_in_order(self):
        self.client.login(username='wiz', password='pw12345!')
        html = self.client.get(reverse('job-create')).content.decode()
        order = ['data-step="title"', 'data-step="where"', 'data-step="category"',
                 'data-step="details"', 'data-step="photo"', 'data-step="price"',
                 'data-step="review"']
        positions = [html.index(marker) for marker in order]
        self.assertEqual(positions, sorted(positions))

    def test_valid_post_still_saves_the_service(self):
        self.client.login(username='wiz', password='pw12345!')
        response = self.client.post(reverse('job-create'), self.data())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Job.objects.get().posted_by, self.worker)

    def test_price_must_be_above_zero(self):
        self.client.login(username='wiz', password='pw12345!')
        for bad in ('0', '-50'):
            response = self.client.post(reverse('job-create'), self.data(salary=bad))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'The price must be more than zero.')
        self.assertEqual(Job.objects.count(), 0)


class PriceOptionTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.worker = User.objects.create_user('opt_w', password='pw12345!', role='worker')
        cls.customer = User.objects.create_user('opt_c', password='pw12345!', role='customer')
        cls.other = User.objects.create_user('opt_c2', password='pw12345!', role='customer')
        cls.category = Category.objects.create(name='Cleaning X', slug='cleaning-x')
        verify(cls.worker)

    def form_data(self, rows, **extra):
        """The job fields plus the price-option rows, as the browser sends them."""
        data = {'title': 'Room cleaning', 'c_name': '', 'location': 'Dhaka',
                'salary': '999', 'description': 'I clean rooms.',
                'categories': [self.category.pk],
                'options-TOTAL_FORMS': str(len(rows)), 'options-INITIAL_FORMS': '0',
                'options-MIN_NUM_FORMS': '0', 'options-MAX_NUM_FORMS': '8'}
        for n, (label, price) in enumerate(rows):
            data[f'options-{n}-label'] = label
            data[f'options-{n}-price'] = price
        data.update(extra)
        return data

    def make_job(self):
        job = Job.objects.create(title='Room cleaning', description='d', location='Dhaka',
                                 salary=200, posted_by=self.worker)
        job.categories.add(self.category)
        job.options.create(label='1200 sq ft', price=200)
        job.options.create(label='1500 sq ft', price=300)
        return job

    def test_worker_posts_a_service_with_options_and_cheapest_becomes_the_price(self):
        self.client.login(username='opt_w', password='pw12345!')
        response = self.client.post(reverse('job-create'),
                                    self.form_data([('1500 sq ft', '300'), ('1200 sq ft', '200')]))
        self.assertEqual(response.status_code, 302)
        job = Job.objects.get()
        self.assertEqual([(o.label, int(o.price)) for o in job.options.all()],
                         [('1200 sq ft', 200), ('1500 sq ft', 300)])   # cheapest first
        self.assertEqual(int(job.salary), 200)                         # not the 999 that was typed

    def test_option_price_must_be_above_zero_and_nothing_is_saved(self):
        self.client.login(username='opt_w', password='pw12345!')
        response = self.client.post(reverse('job-create'), self.form_data([('Small', '0')]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The price must be more than zero.')
        self.assertEqual(Job.objects.count(), 0)

    def test_a_service_without_options_still_works(self):
        self.client.login(username='opt_w', password='pw12345!')
        response = self.client.post(reverse('job-create'), self.form_data([]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(Job.objects.get().salary), 999)

    def test_update_removes_and_adds_options(self):
        job = self.make_job()
        first, second = job.options.all()
        self.client.login(username='opt_w', password='pw12345!')
        data = self.form_data([], salary='200')
        data.update({
            'options-TOTAL_FORMS': '3', 'options-INITIAL_FORMS': '2',
            'options-0-id': first.pk, 'options-0-job': job.pk,
            'options-0-label': '1200 sq ft', 'options-0-price': '200', 'options-0-DELETE': 'on',
            'options-1-id': second.pk, 'options-1-job': job.pk,
            'options-1-label': '1500 sq ft', 'options-1-price': '350',
            'options-2-label': '2000 sq ft', 'options-2-price': '500',
        })
        response = self.client.post(reverse('job-update', args=[job.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual([(o.label, int(o.price)) for o in job.options.all()],
                         [('1500 sq ft', 350), ('2000 sq ft', 500)])
        job.refresh_from_db()
        self.assertEqual(int(job.salary), 350)

    def test_details_page_shows_the_options(self):
        job = self.make_job()
        self.client.login(username='opt_c', password='pw12345!')
        response = self.client.get(reverse('job-details', args=[job.pk]))
        self.assertContains(response, 'Starting from')
        self.assertContains(response, '1500 sq ft')
        self.assertContains(response, 'name="option"')

    def test_customer_must_choose_an_option(self):
        job = self.make_job()
        self.client.login(username='opt_c', password='pw12345!')
        self.client.post(reverse('job-apply', args=[job.pk]))
        self.assertEqual(Application.objects.count(), 0)

    def test_cart_keeps_the_chosen_option_and_total_uses_it(self):
        job = self.make_job()
        big = job.options.get(label='1500 sq ft')
        self.client.login(username='opt_c', password='pw12345!')
        self.client.post(reverse('job-apply', args=[job.pk]), {'option': big.pk})
        application = Application.objects.get()
        self.assertEqual((application.option_label, int(application.price)), ('1500 sq ft', 300))
        response = self.client.get(reverse('cart'))
        self.assertEqual(int(response.context['total_price']), 300)
        self.assertContains(response, '1500 sq ft')

    def test_an_option_of_another_service_is_refused(self):
        job = self.make_job()
        stranger = Job.objects.create(title='Other', description='d', location='x',
                                      salary=1, posted_by=self.worker)
        foreign = stranger.options.create(label='Hack', price=1)
        self.client.login(username='opt_c', password='pw12345!')
        self.client.post(reverse('job-apply', args=[job.pk]), {'option': foreign.pk})
        self.assertEqual(Application.objects.count(), 0)

    def test_price_is_copied_so_a_later_change_does_not_touch_the_booking(self):
        job = self.make_job()
        small = job.options.get(label='1200 sq ft')
        self.client.login(username='opt_c', password='pw12345!')
        self.client.post(reverse('job-apply', args=[job.pk]), {'option': small.pk})
        small.price = 999
        small.save()
        self.assertEqual(int(Application.objects.get().amount), 200)

    def test_old_application_without_a_copied_price_uses_the_service_price(self):
        job = Job.objects.create(title='Old', description='d', location='x',
                                 salary=450, posted_by=self.worker)
        old = Application.objects.create(job=job, applicant=self.customer)
        self.assertIsNone(old.price)
        self.assertEqual(int(old.amount), 450)


class SuspendedWorkerTests(TestCase):
    """A suspended worker's services are hidden and cannot be booked."""

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('sus_w', password=PW, role='worker')
        cls.customer = User.objects.create_user('buyer', password=PW, role='customer')
        cat = Category.objects.first()
        cls.job = Job.objects.create(title='Suspended tap', c_name='Self', description='d',
                                     location='Dhaka', salary=500, posted_by=cls.worker)
        cls.job.categories.add(cat)
        other = User.objects.create_user('ok_w', password=PW, role='worker')
        cls.live = Job.objects.create(title='Live paint', c_name='Self', description='d',
                                      location='Dhaka', salary=300, posted_by=other)
        cls.live.categories.add(cat)
        verify(cls.worker, cat)
        verify(other, cat)

    def suspend(self):
        self.worker.is_active = False
        self.worker.save()

    def test_active_worker_is_visible(self):
        self.assertContains(self.client.get(reverse('job-list')), 'Suspended tap')

    def test_suspended_service_is_hidden_from_list_and_home(self):
        self.suspend()
        listing = self.client.get(reverse('job-list'))
        self.assertNotContains(listing, 'Suspended tap')
        self.assertContains(listing, 'Live paint')
        self.assertNotContains(self.client.get(reverse('home')), 'Suspended tap')

    def test_suspended_service_details_is_404_and_not_in_similar(self):
        self.suspend()
        self.assertEqual(self.client.get(reverse('job-details', args=[self.job.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('job-details', args=[self.live.pk])), 'Suspended tap')

    def test_suspended_service_cannot_be_added_to_the_cart(self):
        self.suspend()
        self.client.force_login(self.customer)
        response = self.client.post(reverse('job-apply', args=[self.job.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Application.objects.exists())

    def test_cart_item_of_a_worker_suspended_later_cannot_be_booked(self):
        DeliveryAddress.objects.create(
            user=self.customer, full_name='B', phone='017', building='1', colony='c',
            region='Dhaka', city='Dhaka', area='a', address='ad')
        app = Application.objects.create(job=self.job, applicant=self.customer)
        self.suspend()
        self.client.force_login(self.customer)
        response = self.client.post(reverse('booking', args=[app.pk]), {'action': 'book'})
        self.assertRedirects(response, reverse('cart'), fetch_redirect_response=False)
        app.refresh_from_db()
        self.assertEqual(app.status, 'cart')

    def test_service_comes_back_when_the_worker_is_activated_again(self):
        self.suspend()
        self.worker.is_active = True
        self.worker.save()
        self.assertContains(self.client.get(reverse('job-list')), 'Suspended tap')


class SkillDocumentTests(PrivateFilesMixin, TestCase):
    """The worker's own page: several documents, add, fix, delete, and the private file."""

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('rahim_w', password=PW, role='worker')
        cls.other = User.objects.create_user('sumon_w', password=PW, role='worker')
        cls.customer = User.objects.create_user('karim_c', password=PW, role='customer')
        cls.cat = Category.objects.first()

    def make(self, worker=None, title='Electrician certificate', status='pending', **extra):
        return SkillDocument.objects.create(worker=worker or self.worker, title=title,
                                            document=pdf(), status=status, **extra)

    def add(self, **extra):
        data = {'title': 'Electrician certificate', 'category': self.cat.pk, 'details': 'BTEB 2024',
                'document': pdf()}
        data.update(extra)
        return self.client.post(reverse('skill-add'), skill_data(data))

    # ---- who may open the pages
    def test_anonymous_goes_to_login(self):
        for name in ('skill-list', 'skill-add'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn('login', response.url)

    def test_customer_is_refused(self):
        self.client.force_login(self.customer)
        for name in ('skill-list', 'skill-add'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    # ---- list
    def test_list_shows_only_my_documents_and_each_status(self):
        self.make(title='My pending one')
        self.make(title='My rejected one', status='rejected', reject_reason='Too blurry')
        self.make(worker=self.other, title='Somebody elses paper')
        self.client.force_login(self.worker)
        page = self.client.get(reverse('skill-list'))
        self.assertContains(page, 'My pending one')
        self.assertContains(page, 'Pending review')
        self.assertContains(page, 'Too blurry')
        self.assertNotContains(page, 'Somebody elses paper')

    def test_empty_list_has_a_friendly_message(self):
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('skill-list')), 'No skill document yet')

    # ---- add
    def test_worker_adds_several_documents(self):
        self.client.force_login(self.worker)
        self.assertRedirects(self.add(title='First'), reverse('skill-list'), fetch_redirect_response=False)
        self.add(title='Second', document=png())
        self.add(title='Third')
        self.assertEqual(SkillDocument.objects.filter(worker=self.worker).count(), 3)
        doc = SkillDocument.objects.get(title='First')
        self.assertEqual((doc.status, doc.worker, doc.category), ('pending', self.worker, self.cat))
        self.assertTrue(doc.document.name.startswith('skill_documents/'))

    def test_form_cannot_set_status_or_worker(self):
        self.client.force_login(self.worker)
        self.add(status='approved', worker=self.other.pk, reviewed_by=self.worker.pk)
        doc = SkillDocument.objects.get()
        self.assertEqual((doc.status, doc.worker, doc.reviewed_by), ('pending', self.worker, None))

    def test_wrong_files_are_refused(self):
        self.client.force_login(self.worker)
        bad = [
            SimpleUploadedFile('virus.exe', b'MZ....', content_type='application/octet-stream'),
            SimpleUploadedFile('fake.pdf', b'not really a pdf'),
            SimpleUploadedFile('fake.png', b'%PDF-1.4 renamed'),
            SimpleUploadedFile('big.pdf', b'%PDF-1.4' + b'0' * (5 * 1024 * 1024 + 1)),
        ]
        for upload in bad:
            self.add(document=upload)
        self.assertFalse(SkillDocument.objects.exists())

    def test_title_and_file_are_required(self):
        self.client.force_login(self.worker)
        self.assertEqual(self.add(title='').status_code, 200)
        self.assertEqual(self.client.post(reverse('skill-add'), skill_data({'title': 'No file'})).status_code, 200)
        self.assertFalse(SkillDocument.objects.exists())

    def test_form_page_can_upload_files(self):
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('skill-add')), 'enctype="multipart/form-data"')

    def test_a_worker_can_keep_only_ten_documents(self):
        for i in range(10):
            self.make(title=f'Paper {i}')
        self.client.force_login(self.worker)
        response = self.client.get(reverse('skill-add'))
        self.assertRedirects(response, reverse('skill-list'), fetch_redirect_response=False)
        self.add(title='Eleventh')
        self.assertEqual(SkillDocument.objects.filter(worker=self.worker).count(), 10)

    # ---- edit
    def test_rejected_document_can_be_fixed_and_goes_back_to_pending(self):
        doc = self.make(status='rejected', reject_reason='Blurry', reviewed_by=self.other)
        old_name = doc.document.name
        self.client.force_login(self.worker)
        response = self.client.post(reverse('skill-edit', args=[doc.pk]), {
            'title': 'Electrician certificate v2', 'category': self.cat.pk, 'details': '', 'document': pdf('new.pdf')})
        self.assertRedirects(response, reverse('skill-list'), fetch_redirect_response=False)
        doc.refresh_from_db()
        self.assertEqual((doc.status, doc.reject_reason, doc.reviewed_by), ('pending', '', None))
        self.assertEqual(doc.title, 'Electrician certificate v2')
        self.assertNotEqual(doc.document.name, old_name)
        self.assertFalse(doc.document.storage.exists(old_name))        # the replaced file is gone

    def test_edit_without_a_new_file_keeps_the_old_one(self):
        doc = self.make(status='rejected', reject_reason='Wrong title')
        name = doc.document.name
        self.client.force_login(self.worker)
        self.client.post(reverse('skill-edit', args=[doc.pk]), {'title': 'Right title', 'category': self.cat.pk, 'details': ''})
        doc.refresh_from_db()
        self.assertEqual((doc.title, doc.document.name, doc.status), ('Right title', name, 'pending'))

    def test_approved_document_cannot_be_edited(self):
        doc = self.make(status='approved')
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(reverse('skill-edit', args=[doc.pk])).status_code, 404)

    def test_cannot_edit_or_delete_somebody_elses_document(self):
        doc = self.make(worker=self.other)
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(reverse('skill-edit', args=[doc.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('skill-delete', args=[doc.pk])).status_code, 404)
        self.assertTrue(SkillDocument.objects.filter(pk=doc.pk).exists())

    # ---- delete
    def test_delete_asks_first_then_removes_row_and_file(self):
        doc = self.make()
        name = doc.document.name
        storage = doc.document.storage
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('skill-delete', args=[doc.pk])), 'Delete this document?')
        self.assertTrue(SkillDocument.objects.filter(pk=doc.pk).exists())
        self.client.post(reverse('skill-delete', args=[doc.pk]))
        self.assertFalse(SkillDocument.objects.filter(pk=doc.pk).exists())
        self.assertFalse(storage.exists(name))

    # ---- the private file
    def test_owner_opens_the_file(self):
        doc = self.make()
        self.client.force_login(self.worker)
        response = self.client.get(reverse('skill-file', args=[doc.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'%PDF-1.4 test')

    def test_nobody_else_can_open_the_file(self):
        doc = self.make()
        url = reverse('skill-file', args=[doc.pk])
        self.assertEqual(self.client.get(url).status_code, 302)             # anonymous: login page
        for user in (self.other, self.customer):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 404, user.username)

    def test_file_has_no_public_address(self):
        doc = self.make()
        self.assertFalse(doc.document.name.startswith('http'))
        self.assertEqual(self.client.get('/media/' + doc.document.name).status_code, 404)

    def test_missing_file_on_disk_is_404_not_500(self):
        doc = self.make()
        doc.document.storage.delete(doc.document.name)
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(reverse('skill-file', args=[doc.pk])).status_code, 404)


class VerifiedBadgeTests(PrivateFilesMixin, TestCase):
    """The Verified badge comes from approved skill documents."""

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('rahim_w', password=PW, role='worker')
        cls.job = Job.objects.create(title='Fix tap', c_name='Self', description='d',
                                     location='Dhaka', salary=500, posted_by=cls.worker)
        cls.job.categories.add(Category.objects.first())

    def doc(self, status, title='Plumber certificate'):
        return SkillDocument.objects.create(worker=self.worker, title=title, status=status,
                                            category=Category.objects.first(), document=pdf())

    def pages(self):
        return (reverse('job-list'), reverse('job-details', args=[self.job.pk]), reverse('home'))

    def test_service_is_hidden_without_an_approved_document(self):
        self.doc('pending'); self.doc('rejected', 'Other')
        self.assertNotContains(self.client.get(reverse('job-list')), 'Fix tap')
        self.assertNotContains(self.client.get(reverse('home')), 'Fix tap')
        self.assertEqual(self.client.get(reverse('job-details', args=[self.job.pk])).status_code, 404)
        self.assertFalse(User.objects.get(pk=self.worker.pk).is_verified)

    def test_one_approved_document_gives_the_badge_everywhere(self):
        self.doc('pending'); self.doc('approved')
        for url in self.pages():
            self.assertContains(self.client.get(url), 'class="verified"', msg_prefix=url)
        self.assertTrue(User.objects.get(pk=self.worker.pk).is_verified)

    def test_details_page_lists_the_verified_skills_only(self):
        self.doc('approved', 'Plumber certificate'); self.doc('pending', 'Secret pending paper')
        page = self.client.get(reverse('job-details', args=[self.job.pk]))
        self.assertContains(page, 'Log in')
        self.assertContains(page, 'Plumber certificate')
        self.assertNotContains(page, 'Secret pending paper')

    def test_deleting_the_approved_document_removes_the_badge(self):
        approved = self.doc('approved')
        self.client.force_login(self.worker)
        self.client.post(reverse('skill-delete', args=[approved.pk]))
        self.assertNotContains(self.client.get(reverse('job-list')), 'class="verified"')

    def test_list_runs_the_same_number_of_queries_for_many_cards(self):
        self.doc('approved')
        for i in range(5):
            w = User.objects.create_user(f'w{i}', password=PW, role='worker')
            verify(w, Category.objects.first())
            job = Job.objects.create(title=f'Job {i}', c_name='Self', description='d', location='Dhaka',
                                     salary=100, posted_by=w)
            job.categories.add(Category.objects.first())
        with self.assertNumQueries(5):     # categories, areas, services + posters, their categories, approved skills
            self.client.get(reverse('job-list'))

    def test_profile_page_shows_the_state(self):
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('profile'), follow=True), 'Not verified yet')
        self.doc('approved')
        self.assertContains(self.client.get(reverse('profile'), follow=True), 'class="verified"')

        

