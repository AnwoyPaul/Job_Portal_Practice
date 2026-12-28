import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Application, Category, DeliveryAddress, Job, Userinfo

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

class OddJobPagesTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.worker = User.objects.create_user('w1', password='pw12345!', role='worker')
        cls.plumbing = Category.objects.create(name='Plumbing X', slug='plumbing-x')
        cls.electric = Category.objects.create(name='Electrical X', slug='electrical-x')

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


def nid(name='nid.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type='application/pdf')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class VerificationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('rahim_w', password='pw12345!', role='worker')
        cls.doc = Userinfo.objects.create(users=cls.worker, firstn='Rahim', add='Dhaka', nid_document=nid())
        cls.job = Job.objects.create(title='Fix tap', c_name='Self', description='d',
                                     location='Dhaka', salary=500, posted_by=cls.worker)

    def approve(self):
        self.doc.status = 'approved'
        self.doc.save()

    def test_badge_hidden_until_approved(self):
        for url in (reverse('job-list'), reverse('job-details', args=[self.job.pk]), reverse('home')):
            self.assertNotContains(self.client.get(url), 'class="verified"', msg_prefix=url)

    def test_badge_shows_after_approval_on_list_details_and_home(self):
        self.approve()
        for url in (reverse('job-list'), reverse('job-details', args=[self.job.pk]), reverse('home')):
            self.assertContains(self.client.get(url), 'class="verified"', msg_prefix=url)

    def test_rejected_worker_has_no_badge(self):
        self.doc.status = 'rejected'
        self.doc.save()
        self.assertNotContains(self.client.get(reverse('job-list')), 'class="verified"')

    def test_worker_without_details_is_not_verified_and_pages_still_work(self):
        other = User.objects.create_user('new_w', password='pw12345!', role='worker')
        Job.objects.create(title='Paint wall', c_name='Self', description='d', location='Dhaka',
                           salary=900, posted_by=other)
        self.assertFalse(other.is_verified)
        self.assertEqual(self.client.get(reverse('job-list')).status_code, 200)

    def test_list_does_not_run_a_query_per_card(self):
        for i in range(5):
            w = User.objects.create_user(f'w{i}', password='pw12345!', role='worker')
            Userinfo.objects.create(users=w, firstn='A', add='x', status='approved', nid_document=nid())
            Job.objects.create(title=f'Job {i}', c_name='Self', description='d', location='Dhaka',
                               salary=100, posted_by=w)
        with self.assertNumQueries(3):          # categories + services (with poster and verification) + their categories; 6 cards, no extra query
            self.client.get(reverse('job-list'))

    def test_profile_page_shows_each_status(self):
        self.client.force_login(self.worker)
        url = reverse('profile')
        self.assertContains(self.client.get(url), 'Pending review')
        self.doc.status, self.doc.reject_reason = 'rejected', 'NID is blurry'
        self.doc.save()
        page = self.client.get(url)
        self.assertContains(page, 'Rejected')
        self.assertContains(page, 'NID is blurry')
        self.approve()
        self.assertContains(self.client.get(url), 'class="verified"')

    def test_profile_page_before_any_details(self):
        other = User.objects.create_user('fresh_w', password='pw12345!', role='worker')
        self.client.force_login(other)
        self.assertContains(self.client.get(reverse('profile')), 'Not submitted yet')

    def test_worker_cannot_approve_himself_through_the_form(self):
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'status': 'approved', 'reviewed_by': self.worker.pk})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')
        self.assertIsNone(self.doc.reviewed_by)

    def test_new_nid_file_sends_an_approved_worker_back_to_pending(self):
        self.approve()
        self.client.force_login(self.worker)
        response = self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'nid_document': nid('new.pdf')})
        self.assertEqual(response.status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_changing_only_the_address_keeps_an_approved_status(self):
        self.approve()
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {'firstn': 'Rahim', 'add': 'Mirpur'})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.add, self.doc.status), ('Mirpur', 'approved'))

    def test_resubmitting_after_a_rejection_goes_back_to_pending(self):
        self.doc.status, self.doc.reject_reason = 'rejected', 'blurry'
        self.doc.save()
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'nid_document': nid('again.pdf')})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('pending', ''))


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
        