from django import forms
from django.contrib import admin
from django.db import models
from django.urls import reverse
from django.db.models import Count
from django.utils.html import format_html

from .models import Application, BookingReview, Category, DeliveryAddress, Job, Payment, PriceOption, SkillDocument, Userinfo


class CategoryAdmin(admin.ModelAdmin):

    list_display = ['name', 'slug', 'is_active', 'job_count']
    list_editable = ['is_active']                      # tick/untick right in the list
    search_fields = ['name']
    prepopulated_fields = {'slug': ('name',)}          # slug fills itself while typing the name

    def get_queryset(self, request):
        # distinct=True: a job joined through the middle table is counted once
        return super().get_queryset(request).annotate(total=Count('jobs', distinct=True))

    @admin.display(description='Jobs', ordering='total')
    def job_count(self, obj):
        return obj.total


class PriceOptionInline(admin.TabularInline):
    # the price options are edited on the job's own page
    model = PriceOption
    extra = 0


class JobAdmin(admin.ModelAdmin):
    inlines = [PriceOptionInline]

    list_display = [
        'picture',
        'title',
        'category_list',
        'c_name',
        'location',
        'salary',
        'posted_by',
        'date_posted',
    ]
    search_fields = ['title', 'c_name', 'posted_by__username']
    list_filter = ['categories', 'location']
    filter_horizontal = ['categories']                 # two-box picker for many categories
    list_display_links = ['picture', 'title']          # click the picture or the title to open the job
    readonly_fields = ['picture']                      # also shown on the edit page, under the file box

    def get_readonly_fields(self, request, obj=None):
        # Staff may edit a service, but only a Skill Reviewer (or the main admin) may approve it
        fields = list(super().get_readonly_fields(request, obj))
        if not request.user.has_perm('jobs.review_skilldocument'):
            fields += ['review_status', 'review_reason']
        return fields

    def get_queryset(self, request):
        # load all categories in one extra query, not one query per job
        return super().get_queryset(request).prefetch_related('categories')

    def get_deleted_objects(self, objs, request):
        # Django asks this before EVERY delete (one service or many ticked ones).
        # Anything we add to "protected" stops the delete and is shown on the page.
        to_delete, count, perms_needed, protected = super().get_deleted_objects(objs, request)
        protected = list(protected) + [f'{job}: it has booking history' for job in objs if job.has_history]
        return to_delete, count, perms_needed, protected

    @admin.display(description='Picture')
    def picture(self, obj):
        # format_html escapes the address, so a strange file name cannot break the page
        if obj.image:
            return format_html(
                '<img src="{}" alt="" style="width:64px;height:64px;object-fit:cover;border-radius:6px">',
                obj.image.url,
            )
        return '-'

    @admin.display(description='Categories')
    def category_list(self, obj):
        return ', '.join(category.name for category in obj.categories.all())


class ApplicationAdmin(admin.ModelAdmin):

    list_display = ['applicant', 'job', 'option_label', 'price', 'status', 'date_applied']
    list_filter = ['status']
    search_fields = ['applicant__username', 'job__title']
    list_select_related = ['applicant', 'job']         # avoids one query per row


class UserinfoAdmin(admin.ModelAdmin):

    list_display = ['users', 'firstn', 'lastn', 'age']
    search_fields = ['users__username', 'firstn', 'lastn']
    # private files have no public address: no "Currently:" link, use our own
    formfield_overrides = {models.FileField: {'widget': forms.FileInput}}
    readonly_fields = ['nid_link']

    @admin.display(description='Saved NID')
    def nid_link(self, obj):
        if not obj.pk or not obj.nid_document:
            return '-'
        return format_html('<a href="{}" target="_blank">Open</a>', reverse('nid-file', args=[obj.pk]))


class SkillDocumentAdmin(admin.ModelAdmin):

    list_display = ['worker', 'title', 'category', 'status', 'created_at']
    list_filter = ['status', 'category']
    search_fields = ['worker__username', 'title']
    formfield_overrides = {models.FileField: {'widget': forms.FileInput}}
    readonly_fields = ['file_link', 'reviewed_by', 'reviewed_at']  # filled by the panel, not typed by hand

    @admin.display(description='Saved file')
    def file_link(self, obj):
        if not obj.pk:
            return '-'
        return format_html('<a href="{}" target="_blank">Open</a>', reverse('skill-file', args=[obj.pk]))


class DeliveryAddressAdmin(admin.ModelAdmin):

    list_display = ['user', 'full_name', 'phone', 'city', 'area']


class PaymentAdmin(admin.ModelAdmin):
    # payments are a record of money: look, do not edit
    list_display = ['tran_id', 'application', 'kind', 'method', 'amount', 'status', 'card_type', 'created_at', 'paid_at']
    list_filter = ['status', 'method', 'kind']
    search_fields = ['tran_id', 'bank_tran_id', 'application__applicant__username']
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Category, CategoryAdmin)
admin.site.register(Job, JobAdmin)
admin.site.register(Application, ApplicationAdmin)
admin.site.register(Userinfo, UserinfoAdmin)
admin.site.register(SkillDocument, SkillDocumentAdmin)
admin.site.register(DeliveryAddress, DeliveryAddressAdmin)
admin.site.register(Payment, PaymentAdmin)


class BookingReviewAdmin(admin.ModelAdmin):
    # a customer's review: an admin can read it, and delete an abusive one
    list_display = ['application', 'rating', 'comment', 'created_at']
    list_filter = ['rating']
    readonly_fields = [f.name for f in BookingReview._meta.fields]

    def has_add_permission(self, request):
        return False


admin.site.register(BookingReview, BookingReviewAdmin)

