from django.contrib import admin
from django.db.models import Count

from .models import Application, Category, DeliveryAddress, Job, Userinfo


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


class JobAdmin(admin.ModelAdmin):

    list_display = [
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

    def get_queryset(self, request):
        # load all categories in one extra query, not one query per job
        return super().get_queryset(request).prefetch_related('categories')

    @admin.display(description='Categories')
    def category_list(self, obj):
        return ', '.join(category.name for category in obj.categories.all())


class ApplicationAdmin(admin.ModelAdmin):

    list_display = ['applicant', 'job', 'status', 'date_applied']
    list_filter = ['status']
    search_fields = ['applicant__username', 'job__title']
    list_select_related = ['applicant', 'job']         # avoids one query per row


class UserinfoAdmin(admin.ModelAdmin):

    list_display = ['users', 'firstn', 'lastn', 'age']
    search_fields = ['users__username', 'firstn', 'lastn']


class DeliveryAddressAdmin(admin.ModelAdmin):

    list_display = ['user', 'full_name', 'phone', 'city', 'area']


admin.site.register(Category, CategoryAdmin)
admin.site.register(Job, JobAdmin)
admin.site.register(Application, ApplicationAdmin)
admin.site.register(Userinfo, UserinfoAdmin)
admin.site.register(DeliveryAddress, DeliveryAddressAdmin)
