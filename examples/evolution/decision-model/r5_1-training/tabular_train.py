"""DM1 research tabular trainer; portable data-only export, no SDK dependency."""
import json
import math
import hashlib
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression, LinearRegression
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def validate_config(config):
    if set(config) != {"route", "objective", "features", "seed"}:
        raise ValueError("config keys")
    if config["route"] not in ("linear", "tree", "rf") or config["objective"] not in ("binary-outcome", "cost-regression"):
        raise ValueError("recipe")
    names = config["features"]
    if not isinstance(names, list) or not names or len(names) > 64 or any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
        raise ValueError("feature schema")
    if type(config["seed"]) is not int or not 0 <= config["seed"] < 2**32:
        raise ValueError("seed")


def arrays(config, rows):
    validate_config(config)
    if not rows or any(set(r) != {"x", "y"} for r in rows):
        raise ValueError("typed training rows")
    if any(not isinstance(r["x"], list) or len(r["x"]) != len(config["features"]) or any(type(v) not in (int, float) or not math.isfinite(v) for v in r["x"]) or type(r["y"]) not in (int, float) or not math.isfinite(r["y"]) for r in rows):
        raise ValueError("numeric projection")
    x, y = np.asarray([r["x"] for r in rows], dtype=float), np.asarray([r["y"] for r in rows], dtype=float)
    if config["objective"] == "binary-outcome" and set(y.tolist()) != {0.0, 1.0}:
        raise ValueError("both binary labels required")
    if config["objective"] == "cost-regression" and np.any(y < 0):
        raise ValueError("negative cost")
    return x, y


def estimator(config):
    binary = config["objective"] == "binary-outcome"
    route, seed = config["route"], config["seed"]
    if route == "linear":
        return LogisticRegression(random_state=seed, max_iter=300) if binary else LinearRegression()
    if route == "tree":
        cls = DecisionTreeClassifier if binary else DecisionTreeRegressor
        return cls(max_depth=4, min_samples_leaf=3, random_state=seed)
    cls = RandomForestClassifier if binary else RandomForestRegressor
    return cls(n_estimators=16, max_depth=4, min_samples_leaf=3, random_state=seed, n_jobs=1)


def tree_data(est, binary):
    t = est.tree_
    values = t.value[:, 0, :]
    if binary:
        values = values[:, 1] / values.sum(axis=1)
    else:
        values = values[:, 0]
    return {"left": t.children_left.tolist(), "right": t.children_right.tolist(), "feature": t.feature.tolist(), "threshold": t.threshold.tolist(), "value": values.tolist()}


def fit(config, rows):
    x, y = arrays(config, rows)
    model = estimator(config).fit(x, y)
    binary = config["objective"] == "binary-outcome"
    if config["route"] == "linear":
        params = {"coef": np.asarray(model.coef_).reshape(-1).tolist(), "bias": float(np.asarray(model.intercept_).reshape(-1)[0])}
    else:
        models = model.estimators_ if config["route"] == "rf" else [model]
        params = {"trees": [tree_data(e, binary) for e in models]}
    artifact = {"schema": "dm1-tabular-model/v1", "config": config, "params": params}
    canonical(artifact)
    return model, artifact


def expected(model, config, x):
    x = np.asarray(x, dtype=float)
    if config["objective"] == "binary-outcome":
        return model.predict_proba(x)[:, 1].tolist()
    return model.predict(x).tolist()


def export(artifact, path):
    content = canonical(artifact) + "\n"
    Path(path).write_text(content, encoding="ascii")
    return hashlib.sha256(content.encode("ascii")).hexdigest()
