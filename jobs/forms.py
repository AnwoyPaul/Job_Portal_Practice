from pathlib import Path

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Case, When
from django.forms import inlineformset_factory
from django.utils.html import format_html

from .models import BookingReview, Category, DeliveryAddress, Job, PriceOption, SkillDocument, Userinfo

BD_LAT_MIN, BD_LAT_MAX = 20.5, 26.7
BD_LNG_MIN, BD_LNG_MAX = 88.0, 92.8

class JobForm(forms.ModelForm):

    class Meta:
        model = Job
        fields = [
            'title',
            'categories',
            'image',
            'c_name',
            'location',
            'salary',
            'description',
        ]

        labels = {
            'title': 'Service Title',
            'categories': 'Select Categories',
            'image': 'Service picture (JPEG, PNG or WebP)',
            'c_name': 'Company Name (if any)',
            'location': 'Service Location',
            'salary': 'Price',
            'description': 'Job Description',
        }

        widgets = {
            # tick boxes: no Ctrl-click needed, works on phones
            'categories': forms.CheckboxSelectMultiple(attrs={'class': 'check-list'}),
            # FileInput (not the default ClearableFileInput): no "Currently: ... Clear" clutter
            'image': forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}),
        }

    def __init__(self, *args, worker=None, **kwargs):
        super().__init__(*args, **kwargs)

        categories = Category.objects.filter(is_active=True)
        self.fields['categories'].help_text = 'Tick one or more categories.'

        # A worker can tick ANY category. The label says which ones are already proved.
        # A service with an unproved category is saved, but customers cannot see it:
        # that rule lives in ONE place, JobQuerySet.public() in models.py.
        if worker is not None:
            proved = worker.verified_category_ids
            self.fields['categories'].label_from_instance = lambda category: (
                format_html('<span class="cat-name">{}</span><small class="cat-tag{}">{}</small>', category.name,
                            *((' is-ok', 'Verified') if category.pk in proved else ('', 'Needs a document')))
            )
            # the kinds of work this worker already proved come first
            categories = categories.order_by(Case(When(pk__in=proved, then=0), default=1), 'name')
            self.fields['categories'].help_text = (
                'Tick what the work really is. A service stays hidden until you have an '
                'approved skill document for every category you tick.'
            )

        self.fields['categories'].queryset = categories
        self.fields['categories'].required = True
        self.fields['image'].help_text = 'Optional. A clear photo of your work gets more bookings. Up to 5 MB.'

    def clean_image(self):

        picture = self.cleaned_data.get('image')

        # check only a file chosen just now; on "update" without a new file
        # Django hands back the old picture, which was checked when it was uploaded
        if 'image' in self.files:

            if picture.size > 5 * 1024 * 1024:
                raise forms.ValidationError(
                    'The picture must be 5 MB or smaller.'
                )

            if picture.image.format not in {'JPEG', 'PNG', 'WEBP'}:
                raise forms.ValidationError(
                    'Choose a JPEG, PNG or WebP picture.'
                )

        return picture

    def clean_salary(self):

        price = self.cleaned_data.get('salary')

        # the model accepts any number, so a price of 0 or -50 would be saved
        if price is not None and price <= 0:
            raise forms.ValidationError(
                'The price must be more than zero.'
            )

        return price



class UserInfoForm(forms.ModelForm):

    class Meta:
        model = Userinfo

        fields = [
            'firstn', 'lastn', 'age', 'add',
            'nid_document',                     # the photo is on the other tab (accounts.ProfileForm)
        ]

        labels = {
            'firstn': 'First name',
            'lastn': 'Last name',
            'age': 'Age',
            'add': 'Address',
            'nid_document': 'National ID document (PDF or PNG)',
        }

        widgets = {
            'add': forms.Textarea(attrs={'rows': 3}),
            'nid_document': forms.FileInput(
                attrs={'accept': '.pdf,.png'},
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        person = self.instance.users
        if self.instance.pk is None:                # first time: start with the name from sign up
            self.initial.update(firstn=person.first_name, lastn=person.last_name)
        self.fields['nid_document'].help_text = (
            'Already uploaded. Choose a file only if you want to replace it.' if self.instance.nid_document
            else 'Private: only you and our staff can open it. Up to 5 MB.'
        )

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


class SkillDocumentForm(forms.ModelForm):
    """The worker adds one skill document: what skill, which kind of work, the file."""

    class Meta:
        model = SkillDocument
        fields = ['title', 'category', 'details', 'document']
        labels = {
            'title': 'What does it prove?',
            'category': 'Kind of work',
            'details': 'Details (school, year, licence number)',
            'document': 'Document (PDF, PNG or JPEG, up to 5 MB)',
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Example: Electrician training certificate'}),
            'details': forms.Textarea(attrs={'rows': 3}),
            'document': forms.FileInput(attrs={'accept': '.pdf,.png,.jpg,.jpeg'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.filter(is_active=True)
        self.fields['category'].empty_label = 'Choose the kind of work'
        self.fields['category'].required = True
        self.fields['document'].help_text = (
            'After approval, logged-in users can open this file from your profile. '
            'Do not upload your NID here.'
        )

    def clean_document(self):

        document = self.cleaned_data.get('document')

        # check only a file that was just uploaded (an old saved file passes).
        # (not "'document' in self.files": on the add page the field is called form-0-document)
        if isinstance(document, UploadedFile):

            if document.size > 5 * 1024 * 1024:
                raise forms.ValidationError('The file must be 5 MB or smaller.')

            extension = Path(document.name).suffix.lower()
            header = document.read(8)
            document.seek(0)

            is_pdf = extension == '.pdf' and header.startswith(b'%PDF-')
            is_png = extension == '.png' and header == b'\x89PNG\r\n\x1a\n'
            is_jpeg = extension in ('.jpg', '.jpeg') and header.startswith(b'\xff\xd8\xff')

            if not (is_pdf or is_png or is_jpeg):
                raise forms.ValidationError('Choose a real PDF, PNG or JPEG file.')

        return document


def skill_formset(slots):
    """A page with several document rows. "slots" = how many more documents this worker may still add."""
    return forms.modelformset_factory(
        SkillDocument, form=SkillDocumentForm,
        extra=1, max_num=slots, validate_max=True,
    )


class BookingReviewForm(forms.ModelForm):
    """Stars and a few words about a finished booking."""

    rating = forms.TypedChoiceField(
        label='Your rating',
        choices=[(5, '5 stars: excellent'), (4, '4 stars: good'), (3, '3 stars: okay'),
                 (2, '2 stars: poor'), (1, '1 star: bad')],
        coerce=int,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = BookingReview
        fields = ['rating', 'comment']
        labels = {'comment': 'Your review (optional)'}
        widgets = {'comment': forms.Textarea(attrs={'rows': 3, 'maxlength': 500,
                                                    'placeholder': 'How was the work? Was the worker on time?'})}


class DeliveryAddressForm(forms.ModelForm):

    class Meta:
        model = DeliveryAddress
        fields = [
            'full_name', 'phone', 'building', 'colony', 'region',
            'city', 'area', 'address', 'd_lat', 'd_lng',
        ]
        labels = {
            'full_name': 'Full Name',
            'phone': 'Phone Number',
            'building': 'Building / House No / Floor / Street',
            'colony': 'Colony / Suburb / Locality / Landmark',
            'region': 'Region',
            'city': 'City',
            'area': 'Area',
            'address': 'Address (details)',
        }
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
            'd_lat': forms.HiddenInput(),
            'd_lng': forms.HiddenInput(),
        }

    def clean(self):
        cleaned = super().clean()
        d_lat = cleaned.get('d_lat')
        d_lng = cleaned.get('d_lng')

        # the pin is optional, but one number alone makes no sense
        if (d_lat is None) != (d_lng is None):
            raise forms.ValidationError('Please place the pin on the map again.')

        # if a pin is given, it must be inside Bangladesh
        if d_lat is not None:
            if not (BD_LAT_MIN <= d_lat <= BD_LAT_MAX and BD_LNG_MIN <= d_lng <= BD_LNG_MAX):
                raise forms.ValidationError('The pin must be inside Bangladesh.')

        return cleaned    
    


class PriceOptionForm(forms.ModelForm):

    class Meta:
        model = PriceOption
        fields = ['label', 'price']
        labels = {
            'label': 'Option (for example 1200 sq ft)',
            'price': 'Price',
        }
        widgets = {
            'label': forms.TextInput(attrs={'placeholder': 'e.g. 1200 sq ft'}),
            'price': forms.NumberInput(attrs={'placeholder': 'Price', 'min': '1'}),
        }

    def clean_price(self):

        price = self.cleaned_data.get('price')

        if price is not None and price <= 0:
            raise forms.ValidationError('The price must be more than zero.')

        return price


# The rows of price options under one service.
# extra=0: no empty row until the worker presses "Add an option".
# can_delete: a saved row can be removed on the update page.
# max_num=8 with validate_max: at most eight options.
PriceOptionFormSet = inlineformset_factory(
    Job,
    PriceOption,
    form=PriceOptionForm,
    extra=0,
    can_delete=True,
    max_num=8,
    validate_max=True,
)
