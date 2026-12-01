from pathlib import Path

from django import forms

from .models import Job, Userinfo



from .models import Userinfo, Job


class JobForm(forms.ModelForm):

    class Meta:
        model = Job

        fields = [
            'title',
            'c_name',
            'location',
            'salary',
            'description',
        ]

        labels = {
            'title': 'Service Title',
            'c_name': 'Company Name(if have)',
            'location': 'Service Location',
            'salary': 'Price',
            'description': 'Job Description',
        }






class UserInfoForm(forms.ModelForm):

    class Meta:
        model = Userinfo

        fields = [
            'firstn', 'lastn', 'age', 'add',
            'profile_picture', 'nid_document',
        ]

        labels = {
            'firstn': 'First name',
            'lastn': 'Last name',
            'age': 'Age',
            'add': 'Address',
            'profile_picture': 'Profile picture (JPEG or PNG)',
            'nid_document': 'National ID document (PDF or PNG)',
        }

        widgets = {
            'profile_picture': forms.FileInput(
                attrs={'accept': 'image/jpeg,image/png'},
            ),
            'nid_document': forms.FileInput(
                attrs={'accept': '.pdf,.png'},
            ),
        }

    def clean_profile_picture(self):

        picture = self.cleaned_data.get('profile_picture')

        if 'profile_picture' in self.files:

            if picture.size > 5 * 1024 * 1024:
                raise forms.ValidationError(
                    'The picture must be 5 MB or smaller.'
                )

            if picture.image.format not in {'JPEG', 'PNG'}:
                raise forms.ValidationError(
                    'Choose a JPEG or PNG picture.'
                )

        return picture

    def clean_nid_document(self):

        document = self.cleaned_data.get('nid_document')

        if 'nid_document' in self.files:

            if document.size > 5 * 1024 * 1024:
                raise forms.ValidationError(
                    'The NID file must be 5 MB or smaller.'
                )

            extension = Path(document.name).suffix.lower()

            header = document.read(8)
            document.seek(0)

            is_pdf = (
                extension == '.pdf'
                and header.startswith(b'%PDF-')
            )

            is_png = (
                extension == '.png'
                and header == b'\x89PNG\r\n\x1a\n'
            )

            if not (is_pdf or is_png):
                raise forms.ValidationError(
                    'Choose a PDF or PNG file for the NID.'
                )

        return document
