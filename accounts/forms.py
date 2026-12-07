from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import CustomUser, Profile

# Rough box around Bangladesh. A pin outside it is almost surely a mistake.
BD_LAT_MIN, BD_LAT_MAX = 20.5, 26.7
BD_LNG_MIN, BD_LNG_MAX = 88.0, 92.8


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

    class Meta:
        model = Profile
        fields = ['phone', 'lat', 'lng', 'area_text', 'avatar']
        labels = {
            'phone': 'Phone Number',
            'area_text': 'Your Area',
            'avatar': 'Profile picture (JPEG or PNG)',
        }
        widgets = {
            'avatar': forms.FileInput(attrs={'accept': 'image/jpeg,image/png'}),
            'lat': forms.HiddenInput(),
            'lng': forms.HiddenInput(),
        }

    def clean(self):
        cleaned = super().clean()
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