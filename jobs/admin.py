from django.contrib import admin

from .models import Job, Application, Userinfo


class JobAdmin(admin.ModelAdmin):

    list_display = [
        'title', 'c_name', 'location',
        'salary', 'posted_by', 'date_posted'
    ]

    search_fields = ['title', 'c_name']

    list_filter = ['location']


class ApplicationAdmin(admin.ModelAdmin):

    list_display = ['applicant', 'job', 'date_applied']


class UserinfoAdmin(admin.ModelAdmin):

    list_display = ['users', 'firstn', 'lastn', 'age']

    search_fields = ['users__username', 'firstn', 'lastn']


admin.site.register(Job, JobAdmin)

admin.site.register(Application, ApplicationAdmin)

admin.site.register(Userinfo, UserinfoAdmin)