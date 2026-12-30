from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .models import Application, Category, DeliveryAddress, Job, PriceOption, SkillDocument, Userinfo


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

    def get_queryset(self, request):
        # load all categories in one extra query, not one query per job
        return super().get_queryset(request).prefetch_related('categories')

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


class SkillDocumentAdmin(admin.ModelAdmin):

    list_display = ['worker', 'title', 'category', 'status', 'created_at']
    list_filter = ['status', 'category']
    search_fields = ['worker__username', 'title']
    readonly_fields = ['reviewed_by', 'reviewed_at']      # filled by the panel, not typed by hand


class DeliveryAddressAdmin(admin.ModelAdmin):

    list_display = ['user', 'full_name', 'phone', 'city', 'area']


admin.site.register(Category, CategoryAdmin)
admin.site.register(Job, JobAdmin)
admin.site.register(Application, ApplicationAdmin)
admin.site.register(Userinfo, UserinfoAdmin)
admin.site.register(SkillDocument, SkillDocumentAdmin)
admin.site.register(DeliveryAddress, DeliveryAddressAdmin)
