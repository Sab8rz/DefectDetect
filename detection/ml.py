import numpy as np
import torch
import os
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from torchvision import models, transforms

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
INPUT_SIZE = 224

_transform = transforms.Compose([
    transforms.Resize((INPUT_SIZE, INPUT_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(mean=MEAN, std=STD),
])

_extractor = None


def get_extractor():
    global _extractor
    if _extractor is None:
        resnet = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V1)
        net = torch.nn.Sequential(*list(resnet.children())[:-1])
        net.eval()
        _extractor = net
    return _extractor


def load_tensor(path):
    with Image.open(path) as im:
        return _transform(im.convert('RGB'))


@torch.no_grad()
def extract_features(paths, progress_cb=None):
    net = get_extractor()
    feats = []
    batch = 16
    for start in range(0, len(paths), batch):
        chunk = paths[start:start + batch]
        tensors = torch.stack([load_tensor(p) for p in chunk])
        out = net(tensors).squeeze(-1).squeeze(-1)
        feats.append(out.numpy())
        if progress_cb:
            progress_cb(min(1.0, (start + len(chunk)) / len(paths)))
    return np.vstack(feats)


def train_and_select(X, y):
    note = ''
    if min(np.bincount(y)) >= 2 and len(y) >= 8:
        Xtr_raw, Xte_raw, ytr, yte = train_test_split(
            X, y, test_size=0.25, stratify=y, random_state=42)
        note = 'Метрики на отложенной выборке (25% данных)'
    else:
        Xtr_raw, Xte_raw, ytr, yte = X, X, y, y
        note = 'Мало данных: метрики посчитаны на обучающей выборке'

    scaler = StandardScaler().fit(Xtr_raw)
    Xtr, Xte = scaler.transform(Xtr_raw), scaler.transform(Xte_raw)

    candidates = {
        'LogisticRegression': LogisticRegression(max_iter=2000, class_weight='balanced'),
        'SVC': SVC(kernel='rbf', probability=True, class_weight='balanced'),
        'RandomForest': RandomForestClassifier(n_estimators=300, class_weight='balanced', random_state=42),
        'KNN': KNeighborsClassifier(n_neighbors=5),
    }

    table = {}
    for name, clf in candidates.items():
        clf.fit(Xtr, ytr)
        pred = clf.predict(Xte)
        table[name] = {
            'accuracy': round(float(accuracy_score(yte, pred)), 4),
            'precision': round(float(precision_score(yte, pred, zero_division=0)), 4),
            'recall': round(float(recall_score(yte, pred, zero_division=0)), 4),
            'f1': round(float(f1_score(yte, pred, zero_division=0)), 4),
        }

    best_name = max(table, key=lambda k: table[k]['f1'])
    artifact = {
        'model': candidates[best_name],
        'model_name': best_name,
        'scaler': scaler,
        'extractor': 'resnet50-imagenet',
        'input_size': INPUT_SIZE,
        'mean': MEAN,
        'std': STD,
        'classes': ['reference', 'defective'],
        'metrics': table[best_name],
    }
    return artifact, table, note


@torch.no_grad()
def predict_paths(artifact, paths):
    net = get_extractor()
    clf, scaler = artifact['model'], artifact['scaler']
    
    feats = []
    batch_size = 32
    for i in range(0, len(paths), batch_size):
        batch_paths = paths[i:i + batch_size]
        tensors = torch.stack([load_tensor(p) for p in batch_paths])
        batch_feats = net(tensors).squeeze(-1).squeeze(-1).numpy()
        feats.append(batch_feats)
    
    all_feats = np.vstack(feats)
    scaled_feats = scaler.transform(all_feats)
    preds = clf.predict(scaled_feats)
    
    probs = None
    if hasattr(clf, 'predict_proba'):
        probs = clf.predict_proba(scaled_feats)
    
    results = []
    for i, path in enumerate(paths):
        pred_label = 'defective' if preds[i] == 1 else 'reference'
        confidence = float(probs[i][preds[i]]) if probs is not None else None
        results.append({
            'filename': os.path.basename(path),
            'label': pred_label,
            'confidence': confidence,
        })
    return results
