import pickle
import time
import os

from celery import shared_task
from django.core.files.base import ContentFile
from django.utils import timezone

from .models import DetectionModel
from . import ml


def _set_progress(model_id, value):
    DetectionModel.objects.filter(pk=model_id).update(progress=min(99, int(value)))


@shared_task(bind=True)
def train_model(self, model_id):
    try:
        model = DetectionModel.objects.get(id=model_id)
    except DetectionModel.DoesNotExist:
        return {'status': 'error', 'message': 'Model not found'}

    start = time.time()
    DetectionModel.objects.filter(pk=model.pk).update(
        status='training', progress=0, started_at=timezone.now(),
        celery_task_id=self.request.id or '',
    )

    try:
        ref_paths = [i.image.path for i in model.images.filter(image_type='reference')]
        def_paths = [i.image.path for i in model.images.filter(image_type='defective')]
        if not ref_paths or not def_paths:
            raise ValueError('Нет изображений для обучения')
        _set_progress(model.pk, 5)

        X_ref = ml.extract_features(ref_paths, lambda f: _set_progress(model.pk, 5 + 35 * f))
        X_def = ml.extract_features(def_paths, lambda f: _set_progress(model.pk, 40 + 35 * f))

        import numpy as np
        X = np.vstack([X_ref, X_def])
        y = np.array([0] * len(ref_paths) + [1] * len(def_paths))

        artifact, table, note = ml.train_and_select(X, y)
        _set_progress(model.pk, 95)

        model.refresh_from_db()
        if model.model_file:
            model.model_file.delete(save=False)
        safe = ''.join(c if c.isalnum() or c in '-_' else '_' for c in model.name)
        model.model_file.save(
            '%s_%s.pkl' % (safe, model.pk.hex[:8]),
            ContentFile(pickle.dumps(artifact, protocol=4)),
            save=False,
        )
        model.status = 'completed'
        model.progress = 100
        model.training_duration = int(time.time() - start)
        model.best_model_name = artifact['model_name']
        model.candidate_metrics = table
        model.metrics_note = note
        for key, value in artifact['metrics'].items():
            setattr(model, key if key != 'f1' else 'f1_score', value)
        model.save()
        return {'model_id': str(model_id), 'status': 'completed', **artifact['metrics']}
    except Exception as exc:
        DetectionModel.objects.filter(pk=model.pk).update(status='failed', progress=0)
        return {'status': 'error', 'message': str(exc)}


@shared_task(bind=True)
def predict_images(self, model_id, pairs):
    from django.core.files import File
    from .models import CheckBatch, CheckItem

    paths = [p[0] for p in pairs]
    try:
        model = DetectionModel.objects.get(id=model_id)
        with model.model_file.open('rb') as f:
            artifact = pickle.load(f)

        results = ml.predict_paths(artifact, paths)

        batch = CheckBatch.objects.create(model=model)
        out = []
        for (path, orig), res in zip(pairs, results):
            item = CheckItem(batch=batch, filename=orig,
                             label=res['label'], confidence=res['confidence'])
            with open(path, 'rb') as fh:
                item.image.save(orig, File(fh), save=True)
            try:
                os.remove(path)
            except OSError:
                pass
            out.append({
                'filename': orig,
                'label': res['label'],
                'confidence': res['confidence'],
                'url': item.image.url,
            })
        return {'batch_id': batch.pk, 'results': out}
    except Exception as exc:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass
        return {'error': str(exc)}
