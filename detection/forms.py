from django import forms
from .models import DetectionModel

MIN_IMAGES = 4


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True

    def value_from_datadict(self, data, files, name):
        return files.getlist(name)


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            if not data:
                return single(data, initial)
            return [single(d, initial) for d in data]
        return [single(data, initial)]


def min_count(files):
    if len(files) < MIN_IMAGES:
        raise forms.ValidationError('Нужно минимум %d изображения (загружено %d).' % (MIN_IMAGES, len(files)))


class DetectionModelForm(forms.ModelForm):
    class Meta:
        model = DetectionModel
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Например: Контроль поверхности листа v1.0'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Опишите назначение модели...'
            }),
        }


class ImageUploadForm(forms.Form):
    reference_images = MultipleImageField(
        label='Эталонные изображения',
        validators=[min_count],
        widget=MultipleFileInput(attrs={'class': 'form-control', 'multiple': True, 'accept': 'image/*'}),
        help_text='Детали без дефектов, минимум 4 фото'
    )
    defective_images = MultipleImageField(
        label='Бракованные изображения',
        validators=[min_count],
        widget=MultipleFileInput(attrs={'class': 'form-control', 'multiple': True, 'accept': 'image/*'}),
        help_text='Детали с дефектами, минимум 4 фото'
    )
