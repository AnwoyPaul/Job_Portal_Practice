from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView


User = get_user_model()


class UserListView(LoginRequiredMixin, UserPassesTestMixin, ListView):

    # Which template will display the user list?
    template_name = 'panel/user_list.html'

    # The template will access the records using "users".
    context_object_name = 'users'

    # Display 9 users on each page.
    paginate_by = 9

    # Only show the newest registered users first.
    def get_queryset(self):
        return (
            User.objects
            .select_related('profile')
            .order_by('-date_joined')
        )

    # Only the main admin and superuser can access this page.
    def test_func(self):
        user = self.request.user

        return (
            user.is_superuser
            or user.role == 'admin'
        )
    