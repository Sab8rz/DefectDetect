from django import forms
from .models import DetectionModel


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True

    def value_from_datadict(self, data, files, name):
        return files.getlist(name)


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_clean = super().clean
        if isinstance(data, (list, tuple)):
            if not data:
                return single_clean(data, initial)
            return [single_clean(d, initial) for d in data]
        return [single_clean(data, initial)]


class DetectionModelForm(forms.ModelForm):
    class Meta:
        model = DetectionModel
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Например: Модель обнаружения трещин v1.0'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Опишите назначение модели...'
            }),
        }


class ImageUploadForm(forms.Form):
    reference_images = MultipleFileField(
        label='Эталонные изображения',
        widget=MultipleFileInput(attrs={
            'class': 'form-control',
            'multiple': True,
            'accept': 'image/*',
        }),
        help_text='Загрузите изображения деталей без дефектов'
    )
