import pickle
import random
import time

from celery import shared_task
from django.core.files.base import ContentFile
from django.db.models import Count
from django.utils import timezone

from .models import DetectionModel


def _fake_artifact(model, metrics):
    stats = list(model.images.filter(image_type='defective')
                 .values('defect_type').annotate(n=Count('id')))
    payload = {
        'format': 'defectdetect-pickle',
        'version': 1,
        'model_id': str(model.id),
        'model_name': model.name,
        'task': 'binary_anomaly_detection',
        'input': {'shape': [224, 224, 3], 'dtype': 'float32', 'normalize': True},
        'classes': ['reference'] + [r['defect_type'] or 'unspecified' for r in stats],
        'dataset': {
            'reference': model.images.filter(image_type='reference').count(),
            'defective': model.images.filter(image_type='defective').count(),
            'by_type': {(r['defect_type'] or 'unspecified'): r['n'] for r in stats},
        },
        'metrics': metrics,
        'threshold': 0.5,
        'weights': [round(random.uniform(-1, 1), 6) for _ in range(4096)],
        'created_at': timezone.now().isoformat(),
    }
    return pickle.dumps(payload, protocol=4)


@shared_task(bind=True)
def train_model(self, model_id):
    try:
        model = DetectionModel.objects.get(id=model_id)
    except DetectionModel.DoesNotExist:
        return {'status': 'error', 'message': 'Model not found'}

    total = random.randint(20, 60)
    start = time.time()
    DetectionModel.objects.filter(pk=model.pk).update(
        status='training', progress=0, started_at=timezone.now(),
        celery_task_id=self.request.id or '',
    )

    try:
        for step in range(1, total + 1):
            time.sleep(1)
            DetectionModel.objects.filter(pk=model.pk).update(
                progress=min(99, int(step * 100 / total))
            )

        precision = round(random.uniform(0.83, 0.97), 4)
        recall = round(random.uniform(0.82, 0.96), 4)
        metrics = {
            'accuracy': round(random.uniform(0.85, 0.98), 4),
            'precision': precision,
            'recall': recall,
            'f1_score': round(2 * precision * recall / (precision + recall), 4),
            'loss': round(random.uniform(0.01, 0.15), 4),
        }
        duration = int(time.time() - start)

        model.refresh_from_db()
        if model.model_file:
            model.model_file.delete(save=False)
        safe = ''.join(c if c.isalnum() or c in '-_' else '_' for c in model.name)
        model.model_file.save(
            '%s_%s.pkl' % (safe, model.pk.hex[:8]),
            ContentFile(_fake_artifact(model, metrics)),
            save=False,
        )
        model.status = 'completed'
        model.progress = 100
        model.training_duration = duration
        for key, value in metrics.items():
            setattr(model, key, value)
        model.save()
        return {'model_id': str(model_id), 'status': 'completed', **metrics}
    except Exception as exc:
        DetectionModel.objects.filter(pk=model.pk).update(status='failed', progress=0)
        return {'status': 'error', 'message': str(exc)}
