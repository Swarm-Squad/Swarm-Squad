"""
Classifier pipelines and hyperparameter grids for the sentinel experiments.

Message embeddings are reduced with PCA inside each pipeline, so the reduction
is refit on every CV fold and never sees held-out episodes.
"""

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

C_GRID = np.logspace(-3, 1, 5)
EMB_COMPONENTS = 15


def preprocess(scalar, emb=()):
    """Standardise scalar features and project message embeddings onto principal components."""
    parts = [("scalar", StandardScaler(), list(scalar))]
    if emb:
        pca = PCA(min(EMB_COMPONENTS, len(emb)), random_state=0)
        reduce = Pipeline([("scale", StandardScaler()), ("pca", pca)])
        parts.append(("emb", reduce, list(emb)))
    return ColumnTransformer(parts)


def logistic(C=np.inf, l1_ratio=0.0):
    """Logistic regression; C=inf is unpenalised, l1_ratio 0/1 is ridge/lasso."""
    l1 = l1_ratio > 0
    return LogisticRegression(
        C=C,
        l1_ratio=l1_ratio,
        solver="saga" if l1 else "lbfgs",
        tol=1e-3 if l1 else 1e-4,
        class_weight="balanced",
        max_iter=3000,
    )


def models(scalar, emb=(), quick=False):
    """name -> (pipeline, grid) for every classifier in the study."""
    C = C_GRID[::2] if quick else C_GRID
    sizes = [k for k in (10, 20) if k <= len(emb)]
    pca = {"pre__emb__pca__n_components": sizes} if sizes and not quick else {}
    specs = {
        "logistic": (logistic(), None),
        "ridge": (logistic(1.0, 0.0), {"clf__C": C}),
        "lasso": (logistic(1.0, 1.0), {"clf__C": C}),
        "elastic_net": (
            logistic(1.0, 0.5),
            {"clf__C": C, "clf__l1_ratio": [0.2, 0.5, 0.8]},
        ),
        "knn": (KNeighborsClassifier(), {"clf__n_neighbors": [5, 15, 45]}),
        "random_forest": (
            RandomForestClassifier(
                300,
                min_samples_leaf=2,
                class_weight="balanced_subsample",
                n_jobs=-1,
                random_state=0,
            ),
            {"clf__max_depth": [6, 12, None]},
        ),
        "svm": (
            SVC(class_weight="balanced"),
            {"clf__C": [1, 10], "clf__gamma": ["scale", 0.05]},
        ),
        "mlp": (
            MLPClassifier((64, 32), early_stopping=True, max_iter=300, random_state=0),
            {"clf__alpha": [1e-4, 1e-2]},
        ),
    }
    return {
        name: (
            Pipeline([("pre", preprocess(scalar, emb)), ("clf", clf)]),
            {} if grid is None else {**grid, **pca},
        )
        for name, (clf, grid) in specs.items()
    }
