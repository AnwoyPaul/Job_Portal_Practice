from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import CustomUser, Profile

# Rough box around Bangladesh. A pin outside it is almost surely a mistake.
BD_LAT_MIN, BD_LAT_MAX = 20.5, 26.7
BD_LNG_MIN, BD_LNG_MAX = 88.0, 92.8


class AccountLoginForm(AuthenticationForm):
    """The normal login form, plus a clear message for a suspended account.
    Django treats a suspended user (is_active = False) like a wrong password.
    We say "suspended" only when the password is RIGHT, so a stranger cannot
    use this form to find out which usernames are suspended."""

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            user = CustomUser.objects.filter(username=username).first()
            if user and not user.is_active and user.check_password(password):
                reason = user.suspension_reason.strip()
                message = 'Your account is suspended.'
                if reason:
                    message += f' Reason: {reason}'
                raise forms.ValidationError(message + ' Please contact support.', code='suspended')

        return super().clean()


class SignupForm(UserCreationForm):
    email = forms.EmailField(required=True)
    username = forms.CharField(required=True)
    role = forms.ChoiceField(
        choices=[
            ('customer', 'Customer'),
            ('worker', 'Worker'),
        ]
    )

    class Meta:
        model = CustomUser
        fields = ['username', 'email', 'first_name', 'last_name', 'role']

    def clean_email(self):
        # one account per email address
        email = self.cleaned_data['email']
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class ProfileForm(forms.ModelForm):

    def __init__(self, *args, user=None, **kwargs):
        # the view passes the logged-in user, so the form knows the role
        self.user = user
        super().__init__(*args, **kwargs)
        if user is None or user.role != 'worker':
            for name in ('experience_years', 'work_days', 'work_from', 'work_to'):
                del self.fields[name]
        else:
            self.initial['work_days'] = self.instance.day_keys
 
    work_days = forms.MultipleChoiceField(
        choices=Profile.DAYS, required=False, label='Working days',
        widget=forms.CheckboxSelectMultiple,
    )
 
    def clean_work_days(self):
        return ','.join(self.cleaned_data['work_days'])

    class Meta:
        model = Profile
        fields = ['phone', 'lat', 'lng', 'area_text', 'avatar', 'bio', 'languages',
                  'experience_years', 'work_days', 'work_from', 'work_to']
        labels = {
            'phone': 'Phone Number',
            'area_text': 'Your Area',
            'avatar': 'Profile picture (JPEG or PNG)',
            'bio': 'About me',
            'languages': 'Languages (for example: Bangla, English)',
            'experience_years': 'Years of experience',
            'work_from': 'Working from',
            'work_to': 'Working until',
        }
        widgets = {
            'avatar': forms.FileInput(attrs={'accept': 'image/jpeg,image/png'}),
            'lat': forms.HiddenInput(),
            'lng': forms.HiddenInput(),
            'bio': forms.Textarea(attrs={'rows': 4}),
            'work_from': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
            'work_to': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
        }

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get('work_from'), cleaned.get('work_to')
        if (start is None) != (end is None) or (start and start >= end):
            raise forms.ValidationError('Give both working times, the start before the end.')
 
        lat = cleaned.get('lat')
        lng = cleaned.get('lng')

        # 1. both numbers or none
        if (lat is None) != (lng is None):
            raise forms.ValidationError('Please choose a place on the map.')

        # 2. a worker must choose a place (customers may skip it)
        if lat is None:
            if self.user is not None and self.user.role == 'worker':
                raise forms.ValidationError('Workers must choose their work location on the map.')
            return cleaned

        # 3. the pin must be inside Bangladesh
        if not (BD_LAT_MIN <= lat <= BD_LAT_MAX and BD_LNG_MIN <= lng <= BD_LNG_MAX):
            raise forms.ValidationError('The pin must be inside Bangladesh.')

        return cleaned

    def clean_avatar(self):
        picture = self.cleaned_data['avatar']

        if 'avatar' in self.files:
            if picture.size > 5 * 1024 * 1024:
                raise forms.ValidationError('The picture must be 5 MB or smaller.')
            if picture.image.format not in {'JPEG', 'PNG'}:
                raise forms.ValidationError('Choose a JPEG or PNG picture.')

        return picture

    