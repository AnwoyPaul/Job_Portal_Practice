from django.contrib.auth.forms import UserCreationForm
from .models import CustomUser,Profile
from django import forms



class SignupForm(UserCreationForm):
    email = forms.EmailField(required=True)
    username=forms.CharField(required=True)
    role= forms.ChoiceField(
        choices=[
            ('customer', 'Customer'),
            ('worker', 'Worker'),
        ]
    )
    class Meta:
        model = CustomUser
        fields= ['username','email','first_name','last_name','role']

class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            'phone', 'lat', 'lng', 'area_text', 'avatar',
        ]
        labels = {
            'phone': 'Phone Number',
            'lat': ' latitude ',
            'lng': ' longitude',
            'area_text': 'Your Area',
            'avatar': 'Profile picture (JPEG or PNG)',
            
        }
        widgets = {
            'avatar': forms.FileInput(
                attrs={'accept': 'image/jpeg,image/png'},
            ),
            'lat': forms.HiddenInput(),
            'lng': forms.HiddenInput(),

        }
    def clean_avatar(self):
        picture = self.cleaned_data['avatar']

        if 'avatar' in self.files:
            if picture.size > 5 * 1024 * 1024:
                raise forms.ValidationError('The picture must be 5 MB or smaller.')

            if picture.image.format not in {'JPEG', 'PNG'}:
                raise forms.ValidationError('Choose a JPEG or PNG picture.')

        return picture
