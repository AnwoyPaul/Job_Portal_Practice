from django.contrib import admin
from django.db.models import Count
from .models import Application,Category, DeliveryAddress, Job, Userinfo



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

    search_fields = ['title', 'c_name']

    list_filter = ['categories', 'location']

    filter_horizontal = ['categories']

    @admin.display(description='Categories')
    def category_list(self, obj):
        return ', '.join(
            category.name
            for category in obj.categories.all()
        )



class ApplicationAdmin(admin.ModelAdmin):

        list_display = ['applicant', 'job', 'status', 'date_applied']


class UserinfoAdmin(admin.ModelAdmin):

    list_display = ['users', 'firstn', 'lastn', 'age']

    search_fields = ['users__username', 'firstn', 'lastn']

class DeliveryAddressAdmin(admin.ModelAdmin):

        list_display = ['user', 'full_name', 'phone', 'city', 'area']

class CategoryAdmin(admin.ModelAdmin):
      list_display=['name','slug','is_active','job_count']
      list_editable=['is_active']
      search_fields=['name']
      prepopulated_fields={'slug':('name',)}

      def get_queryset(self, request):
            return super().get_queryset(request).annotate(total=Count('jobs'))
      @admin.display(description='jobs',ordering='total')
      def job_count(self,obj):
            return obj.total
      
      
admin.site.register(Category,CategoryAdmin)
admin.site.register(DeliveryAddress, DeliveryAddressAdmin)

admin.site.register(Job, JobAdmin)

admin.site.register(Application, ApplicationAdmin)

admin.site.register(Userinfo, UserinfoAdmin)