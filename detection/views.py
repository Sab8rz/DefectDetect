import re
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, FileResponse
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from .models import DetectionModel, TrainingImage, DEFECT_TYPE_CHOICES
from .forms import DetectionModelForm, ImageUploadForm
from .tasks import train_model

BATCH_KEY = re.compile(r'^defective_images_(\d+)$')


def dashboard(request):
    """Главная страница - список всех моделей."""
    models_list = DetectionModel.objects.all()
    context = {
        'models': models_list,
        'total_models': models_list.count(),
        'completed_models': models_list.filter(status='completed').count(),
        'training_models': models_list.filter(status='training').count(),
    }
    return render(request, 'detection/dashboard.html', context)


def create_model(request):
    """Создание модели: эталонные фото + пачки брака по типам дефектов."""
    batch_errors = []

    if request.method == 'POST':
        form = DetectionModelForm(request.POST)
        image_form = ImageUploadForm(request.POST, request.FILES)

        valid_types = dict(DEFECT_TYPE_CHOICES)
        batches = []
        for key in request.FILES:
            match = BATCH_KEY.match(key)
            if not match:
                continue
            index = match.group(1)
            files = request.FILES.getlist(key)
            if files:
                batches.append((int(index), request.POST.get('defect_type_' + index, ''), files))
        batches.sort(key=lambda item: item[0])

        if not batches:
            batch_errors.append('Добавьте хотя бы одну пачку бракованных изображений.')

        seen = set()
        for _, dtype, _files in batches:
            if dtype not in valid_types:
                batch_errors.append('У каждой пачки должен быть выбран тип дефекта.')
            elif dtype in seen:
                batch_errors.append('Тип «%s» указан больше одного раза.' % valid_types[dtype])
            seen.add(dtype)
        batch_errors = list(dict.fromkeys(batch_errors))

        if form.is_valid() and image_form.is_valid() and not batch_errors:
            with transaction.atomic():
                detection_model = form.save()

                for img in image_form.cleaned_data['reference_images']:
                    TrainingImage.objects.create(
                        model=detection_model, image=img,
                        image_type='reference', filename=img.name
                    )

                for _, dtype, files in batches:
                    for img in files:
                        TrainingImage.objects.create(
                            model=detection_model, image=img,
                            image_type='defective', filename=img.name,
                            defect_type=dtype
                        )

            train_model.delay(str(detection_model.id))
            messages.success(request, 'Модель «%s» создана. Обучение запущено.' % detection_model.name)
            return redirect('model_detail', pk=detection_model.id)
    else:
        form = DetectionModelForm()
        image_form = ImageUploadForm()

    return render(request, 'detection/create_model.html', {
        'form': form,
        'image_form': image_form,
        'defect_types': DEFECT_TYPE_CHOICES,
        'batch_errors': batch_errors,
    })


def model_detail(request, pk):
    """Детальная страница модели."""
    model = get_object_or_404(DetectionModel, pk=pk)
    reference_images = model.images.filter(image_type='reference')
    defective_images = model.images.filter(image_type='defective')
    labels = dict(TrainingImage.DEFECT_TYPE_CHOICES)
    defect_stats = [
        {'label': labels.get(row['defect_type']) or 'Не указан', 'count': row['count']}
        for row in defective_images.values('defect_type')
                                   .annotate(count=Count('id'))
                                   .order_by('-count')
    ]
    
    context = {
        'model': model,
        'reference_images': reference_images,
        'defective_images': defective_images,
        'reference_count': reference_images.count(),
        'defective_count': defective_images.count(),
        'defect_stats': defect_stats,
        'defect_types': DEFECT_TYPE_CHOICES,
    }
    return render(request, 'detection/model_detail.html', context)


@require_http_methods(["POST"])
def retrain_model(request, pk):
    """Переобучение модели."""
    model = get_object_or_404(DetectionModel, pk=pk)
    
    # Сбрасываем метрики и статус
    model.status = 'pending'
    model.accuracy = None
    model.precision = None
    model.recall = None
    model.f1_score = None
    model.loss = None
    model.training_duration = None
    model.save()
    
    # Запускаем новое обучение
    train_model.delay(str(model.id))
    
    messages.success(request, f'Переобучение модели "{model.name}" запущено.')
    return redirect('model_detail', pk=pk)


def check_model_status(request, pk):
    """API для проверки статуса модели (AJAX polling)."""
    model = get_object_or_404(DetectionModel, pk=pk)
    data = {
        'status': model.status,
        'status_display': model.get_status_display(),
        'accuracy': model.accuracy,
        'precision': model.precision,
        'recall': model.recall,
        'f1_score': model.f1_score,
        'loss': model.loss,
        'training_duration': model.training_duration,
    }
    return JsonResponse(data)


def download_model(request, pk):
    """Скачивание обученной модели."""
    model = get_object_or_404(DetectionModel, pk=pk, status='completed')
    
    # В прототипе возвращаем заглушку
    # В реальном приложении здесь будет файл обученной модели
    if model.model_file:
        return FileResponse(model.model_file.open(), as_attachment=True, 
                          filename=f'{model.name}_model.pkl')
    
    # Создаём заглушку файла модели
    from django.core.files.base import ContentFile
    import json
    
    model_data = json.dumps({
        'model_name': model.name,
        'accuracy': model.accuracy,
        'precision': model.precision,
        'recall': model.recall,
        'f1_score': model.f1_score,
        'loss': model.loss,
        'training_duration': model.training_duration,
        'note': 'Это прототип. В реальном приложении здесь будет файл модели (PyTorch/TensorFlow).'
    }, ensure_ascii=False, indent=2)
    
    content = ContentFile(model_data.encode('utf-8'))
    return FileResponse(content, as_attachment=True, 
                       filename=f'{model.name}_model.json',
                       content_type='application/json')


@require_http_methods(["DELETE", "POST"])
def delete_model(request, pk):
    """Удаление модели."""
    model = get_object_or_404(DetectionModel, pk=pk)
    model.delete()
    messages.success(request, 'Модель удалена.')
    return redirect('dashboard')
