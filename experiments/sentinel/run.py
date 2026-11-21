"""
Reproduce every sentinel table and figure.

    uv run python experiments/sentinel/run.py [--quick]

Reads SENTINEL_DIR/data/{train,gen16} and writes SENTINEL_DIR/results/
{figures/*.png, tables/*.csv|tex, metrics.json}. Windows of one episode are
strongly correlated, so the test split and every CV fold are grouped by episode.
"""

import argparse
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from models import models, preprocess
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, GroupKFold, GroupShuffleSplit

from swarm_squad import config
from swarm_squad.scripts.sentinel import dataset
from swarm_squad.scripts.sentinel.features import LABELS, LANGUAGE, NUMERIC, emb_columns

plt.switch_backend("Agg")

CLASSES = ["nominal", "jammed", "spoofed"]
PROBLEMS = {"binary": "compromised", "multiclass": "status3"}
SCORING = {"binary": "average_precision", "multiclass": "f1_macro"}
SVM_ROWS = 15_000  # RBF SVM is quadratic in rows; fit it on a stratified subsample
# A feature "enters" the lasso path once its standardised coefficient exceeds this;
# saga stops at a tolerance and leaves negligible non-zero coefficients behind
LASSO_ENTRY = 0.05


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true", help="Few episodes, small grids"
    )
    args = parser.parse_args(argv)
    out = config.SENTINEL_DIR / "results"
    for sub in ("figures", "tables"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    _, windows = dataset.load("train")
    gen = dataset.load("gen16")[1] if "gen16" in dataset.datasets() else None
    if args.quick:
        windows = windows[windows["episode"] < 40]
        gen = None if gen is None else gen[gen["episode"] < 10]
    test_eps = _test_episodes(windows)
    sets = _feature_sets(windows)
    metrics = {
        "data": _describe(windows, gen, out),
        "supervised_episodes": _supervised(windows),
    }
    _feature_figure(windows, out)

    fitted = {}
    for problem, target in PROBLEMS.items():
        rows = []
        for label, (rows_of, scalar, emb) in sets.items():
            train, test = _split(windows[rows_of], test_eps)
            for name, (pipe, grid) in models(scalar, emb, args.quick).items():
                model = _tune(name, pipe, grid, train, scalar + emb, target, problem)
                fitted[problem, label, name] = (model, scalar + emb)
                rows.append(
                    {
                        "features": label,
                        "model": name,
                        **_evaluate(model, test, scalar + emb, target, problem),
                    }
                )
                print(f"{problem:10s} {label:22s} {name:14s} done", flush=True)
        table = pd.DataFrame(rows)
        _save(table, out, problem)
        metrics[problem] = table.to_dict("records")
        if problem == "binary":
            _curves(fitted, windows, test_eps, sets, out)
        else:
            _confusions(fitted, windows, test_eps, sets, out)

    best = "combined" if "combined" in sets else "numeric"
    metrics["llm_vote"] = _llm_vote(windows, test_eps, out)
    metrics["lrt"] = _lrt(windows, test_eps, out)
    _lasso_path(windows[sets[best][0]], test_eps, *sets[best][1:], out, args.quick)
    _importance(
        fitted["binary", best, "random_forest"],
        windows[sets[best][0]],
        test_eps,
        sets[best],
        out,
    )
    if gen is not None:
        metrics["generalization"] = _generalization(fitted, gen, sets, out)
    _summary(metrics, out)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    print(f"Results in {out}")


def _test_episodes(windows, seed=0):
    """20% of episodes, held out from all tuning."""
    eps = windows["episode"]
    _, test = next(
        GroupShuffleSplit(1, test_size=0.2, random_state=seed).split(eps, groups=eps)
    )
    return set(eps.iloc[test])


def _feature_sets(windows):
    """label -> (row mask, scalar features, embedding columns)."""
    every = pd.Series(True, index=windows.index)
    sets = {"numeric": (every, NUMERIC, [])}
    if "flag_any" in windows:
        supervised = windows["flag_any"].notna()
        if not supervised.all():
            sets["numeric (supervised)"] = (supervised, NUMERIC, [])
        sets["combined"] = (supervised, NUMERIC + LANGUAGE, emb_columns(windows))
    return sets


def _supervised(windows):
    if "flag_any" not in windows:
        return 0
    return int(windows.loc[windows["flag_any"].notna(), "episode"].nunique())


def _tune(name, pipe, grid, train, cols, target, problem):
    if name == "svm" and len(train) > SVM_ROWS:
        train = train.groupby(target, group_keys=False).sample(
            frac=SVM_ROWS / len(train), random_state=0
        )
    search = GridSearchCV(
        pipe, grid, scoring=SCORING[problem], cv=GroupKFold(5), n_jobs=-1
    )
    return search.fit(train[cols], train[target], groups=train["episode"])


def _scores(model, X):
    return (
        model.predict_proba(X)
        if hasattr(model, "predict_proba")
        else model.decision_function(X)
    )


def _evaluate(model, test, cols, target, problem):
    y, pred, score = test[target], model.predict(test[cols]), _scores(model, test[cols])
    if problem == "binary":
        s = score[:, 1] if score.ndim == 2 else score
        return dict(
            precision=precision_score(y, pred, zero_division=0),
            recall=recall_score(y, pred, zero_division=0),
            f1=f1_score(y, pred, zero_division=0),
            roc_auc=roc_auc_score(y, s),
            pr_auc=average_precision_score(y, s),
        )
    per_class = recall_score(y, pred, labels=[0, 1, 2], average=None, zero_division=0)
    proba = hasattr(model, "predict_proba")
    return dict(
        macro_f1=f1_score(y, pred, average="macro"),
        recall_nominal=per_class[0],
        recall_jammed=per_class[1],
        recall_spoofed=per_class[2],
        precision_spoofed=precision_score(
            y, pred, labels=[2], average="macro", zero_division=0
        ),
        roc_auc_ovr=roc_auc_score(y, score, multi_class="ovr") if proba else np.nan,
    )


def _split(data, test_eps):
    test = data["episode"].isin(test_eps)
    return data[~test], data[test]


def _curves(fitted, windows, test_eps, sets, out):
    for label, (rows_of, *_) in sets.items():
        _, test = _split(windows[rows_of], test_eps)
        fig, (roc, pr) = plt.subplots(1, 2, figsize=(11, 4.5))
        for (problem, set_label, name), (model, cols) in fitted.items():
            if problem != "binary" or set_label != label:
                continue
            s = _scores(model, test[cols])
            s = s[:, 1] if s.ndim == 2 else s
            roc.plot(*roc_curve(test["compromised"], s)[:2], label=name)
            precision, recall, _ = precision_recall_curve(test["compromised"], s)
            pr.plot(recall, precision, label=name)
        if label == "combined":
            vote = test["n_agree"] >= 2
            pr.scatter(recall_score(test["compromised"], vote), precision_score(test["compromised"], vote),
                       marker="*", s=180, c="k", zorder=5, label="LLM majority vote")  # fmt: skip
        roc.plot([0, 1], [0, 1], "k:", lw=1)
        roc.set(
            xlabel="False positive rate",
            ylabel="True positive rate",
            title=f"ROC ({label} features)",
        )
        pr.set(
            xlabel="Recall",
            ylabel="Precision",
            title=f"Precision-recall ({label} features)",
        )
        pr.legend(fontsize=8)
        _figure(fig, out, f"roc_pr_{_slug(label)}")


def _confusions(fitted, windows, test_eps, sets, out):
    label = "combined" if "combined" in sets else "numeric"
    _, test = _split(windows[sets[label][0]], test_eps)
    chosen = [
        (n, m, c)
        for (p, s, n), (m, c) in fitted.items()
        if p == "multiclass" and s == label
    ]
    fig, axes = plt.subplots(2, 4, figsize=(15, 7))
    for ax, (name, model, cols) in zip(axes.flat, chosen):
        ConfusionMatrixDisplay.from_predictions(
            test["status3"], model.predict(test[cols]), labels=[0, 1, 2], display_labels=CLASSES,
            normalize="true", values_format=".2f", colorbar=False, ax=ax,
        )  # fmt: skip
        ax.set_title(name)
    _figure(fig, out, f"confusion_{_slug(label)}")


def _llm_vote(windows, test_eps, out):
    """Score the agents' own flags as a classifier on the supervised test windows."""
    if "n_agree" not in windows or windows["n_agree"].isna().all():
        return []
    _, test = _split(windows[windows["n_agree"].notna()], test_eps)
    y, rows = test["compromised"], []
    for rule, k in (("any agent", 1), ("majority (2 of 3)", 2), ("all three", 3)):
        pred = test["n_agree"] >= k
        rows.append(
            dict(rule=rule, precision=precision_score(y, pred, zero_division=0),
                 recall=recall_score(y, pred, zero_division=0), f1=f1_score(y, pred, zero_division=0))
        )  # fmt: skip
    table = pd.DataFrame(rows)
    table["roc_auc (n_agree)"] = roc_auc_score(y, test["n_agree"] + test["conf"] / 10)
    _save(table, out, "llm_vote")
    return table.to_dict("records")


def _lrt(windows, test_eps, out):
    """Nested logistic models on training windows: numeric vs numeric + language (likelihood ratio)."""
    if "flag_any" not in windows or windows["flag_any"].isna().all():
        return {}
    train, _ = _split(windows[windows["flag_any"].notna()], test_eps)
    emb = emb_columns(train)
    full = sm.add_constant(preprocess(NUMERIC + LANGUAGE, emb).fit_transform(train))
    reduced = 1 + len(NUMERIC)
    # Keep only language columns that add rank, so the models stay nested and identifiable
    keep = list(range(reduced))
    for j in range(reduced, full.shape[1]):
        if np.linalg.matrix_rank(full[:, keep + [j]]) > len(keep):
            keep.append(j)
    fits = {}
    for label, X in (("numeric", full[:, :reduced]), ("combined", full[:, keep])):
        try:
            fits[label] = sm.Logit(train["compromised"].to_numpy(), X).fit(
                disp=0, maxiter=500
            )
        except Exception as e:  # e.g. perfect separation
            print(f"LRT {label} model failed: {e}")
            return {}
    lr = 2 * (fits["combined"].llf - fits["numeric"].llf)
    df = fits["combined"].df_model - fits["numeric"].df_model
    result = dict(
        lr_statistic=lr,
        df=df,
        p_value=stats.chi2.sf(lr, df),
        pseudo_r2_numeric=fits["numeric"].prsquared,
        pseudo_r2_combined=fits["combined"].prsquared,
        n_windows=len(train),
    )
    _save(pd.DataFrame([result]), out, "lrt")
    return result


def _lasso_path(data, test_eps, scalar, emb, out, quick):
    train, _ = _split(data, test_eps)
    pre = preprocess(scalar, emb).fit(train)
    X = pre.transform(train)
    names = list(scalar) + [
        f"message PC{i + 1}" for i in range(X.shape[1] - len(scalar))
    ]
    Cs = np.logspace(-4, 0, 8 if quick else 25)
    clf = LogisticRegression(
        l1_ratio=1,
        solver="saga",
        class_weight="balanced",
        max_iter=5000,
        warm_start=True,
    )
    path = np.array(
        [clf.set_params(C=C).fit(X, train["compromised"]).coef_[0].copy() for C in Cs]
    )
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for j, name in enumerate(names):
        language = name not in NUMERIC
        ax.plot(Cs, path[:, j], color="tab:red" if language else "tab:blue", lw=1.8 if language else 1.2,
                alpha=1 if language else 0.7, label=LABELS.get(name, name))  # fmt: skip
    ax.set(xscale="log", xlabel="C (inverse L1 penalty)", ylabel="Standardised coefficient",
           title="Lasso path, compromised vs nominal (red: language features)")  # fmt: skip
    ax.axhline(0, color="k", lw=0.5)
    ax.legend(fontsize=7, ncol=2, loc="upper left")
    _figure(fig, out, "lasso_path")
    entered = np.abs(path) > LASSO_ENTRY
    order = pd.DataFrame(
        {
            "feature": names,
            "enters_at_C": np.where(entered.any(0), Cs[entered.argmax(0)], np.nan),
        }
    )
    _save(
        order.sort_values("enters_at_C", ascending=True, na_position="last"),
        out,
        "lasso_entry",
    )


def _importance(fit, data, test_eps, feature_set, out, repeats=5):
    """Permutation importance on held-out windows; message embeddings are permuted as one block."""
    (model, cols), (_, scalar, emb) = fit, feature_set
    _, test = _split(data, test_eps)
    X, y = test[cols], test["compromised"]
    groups = {LABELS[c]: [c] for c in scalar} | (
        {"Message embedding": list(emb)} if emb else {}
    )
    rng = np.random.default_rng(0)

    def pr_auc(frame):
        return average_precision_score(y, model.predict_proba(frame)[:, 1])

    base, rows = pr_auc(X), []
    for label, members in groups.items():
        drops = []
        for _ in range(repeats):
            shuffled = X.copy()
            shuffled[members] = X[members].to_numpy()[rng.permutation(len(X))]
            drops.append(base - pr_auc(shuffled))
        rows.append({"feature": label, "mean": np.mean(drops), "std": np.std(drops)})
    table = pd.DataFrame(rows).sort_values("mean")
    fig, ax = plt.subplots(figsize=(8, 0.35 * len(table) + 1.5))
    ax.barh(table["feature"], table["mean"], xerr=table["std"], color="tab:blue")
    ax.set(
        xlabel="Drop in PR AUC when permuted",
        title="Random forest permutation importance (test episodes)",
    )
    _figure(fig, out, "permutation_importance")
    _save(table.iloc[::-1], out, "permutation_importance")


def _generalization(fitted, gen, sets, out):
    """Models trained on 10-UAV episodes, scored on the 16-UAV, stronger-spoofing set."""
    rows = []
    supervised = (
        gen["flag_any"].notna()
        if "flag_any" in gen
        else pd.Series(False, index=gen.index)
    )
    for (problem, label, name), (model, cols) in fitted.items():
        data = gen if label == "numeric" else gen[supervised]
        if data.empty or not set(cols) <= set(data.columns):
            continue
        rows.append({"problem": problem, "features": label, "model": name,
                     **_evaluate(model, data, cols, PROBLEMS[problem], problem)})  # fmt: skip
    table = pd.DataFrame(rows)
    _save(table, out, "generalization")
    return table.to_dict("records")


def _describe(windows, gen, out):
    rows = []
    for name, data in (("train", windows), ("gen16", gen)):
        if data is None:
            continue
        counts = data["status3"].value_counts().reindex([0, 1, 2], fill_value=0)
        rows.append({"dataset": name, "episodes": data["episode"].nunique(), "windows": len(data),
                     **{c: int(n) for c, n in zip(CLASSES, counts)}})  # fmt: skip
    table = pd.DataFrame(rows)
    _save(table, out, "dataset")
    return table.to_dict("records")


def _feature_figure(windows, out):
    fig, axes = plt.subplots(2, 4, figsize=(14, 6))
    for ax, feature in zip(
        axes.flat,
        [
            "res_mean",
            "res_max",
            "vel_innov",
            "form_err",
            "gnss_jitter",
            "pdr",
            "latency",
            "rssi_var",
        ],
    ):
        ax.boxplot(
            [windows.loc[windows["status3"] == k, feature] for k in range(3)],
            showfliers=False,
        )
        ax.set_xticks([1, 2, 3], CLASSES)
        ax.set_title(LABELS[feature], fontsize=10)
    fig.suptitle("Window features by true status (training data)")
    _figure(fig, out, "feature_distributions")


def _summary(metrics, out):
    """One compact table for the web app's results tab."""
    binary = pd.DataFrame(metrics["binary"])[
        ["features", "model", "precision", "recall", "f1", "pr_auc"]
    ]
    multi = pd.DataFrame(metrics["multiclass"])[
        ["features", "model", "macro_f1", "recall_spoofed"]
    ]
    _save(
        binary.merge(multi, on=["features", "model"]).round(3),
        out,
        "summary",
        latex=False,
    )


def _save(table, out, name, latex=True):
    table.to_csv(out / "tables" / f"{name}.csv", index=False)
    if latex:
        (out / "tables" / f"{name}.tex").write_text(
            table.to_latex(index=False, float_format=_number, na_rep="--").replace(
                "_", r"\_"
            )
        )


def _number(x):
    """Three decimals, or significant figures for values (like p-values) below 0.001."""
    return f"{x:.2g}" if 0 < abs(x) < 1e-3 else f"{x:.3f}"


def _figure(fig, out, name):
    fig.tight_layout()
    fig.savefig(out / "figures" / f"{name}.png", dpi=150)
    plt.close(fig)


def _slug(label):
    return label.replace(" (", "_").replace(")", "").replace(" ", "_")


if __name__ == "__main__":
    main()
