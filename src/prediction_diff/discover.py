"""Find groups that got worse when nobody logged the column that defines them.

``prediction-diff slices`` can only search groups that per-case metadata spells out. A
regression often lives in a group nobody thought to log: one kind of request,
one phrasing, one sort of image. This module looks for such groups in an
embedding of the inputs instead, and keeps the same guarantee as the metadata
search: the chance of reporting any group that did not truly lose accuracy is
held at ``alpha``.

How it stays honest. Every candidate group is built from the embedding
alone, before any prediction is looked at, exactly as ``prediction-diff slices`` builds its
groups from metadata:

1. **Groups of similar inputs.** The cells of spherical k-means clusterings at
   several sizes (k = 8, 16, 32, 64, 128), and the neighbourhood of every case
   (its 15, 25 and 40 nearest neighbours by cosine similarity). Duplicates are
   removed; groups smaller than ``min_size`` are dropped.
2. **Test each group** with the exact one-sided McNemar test: do new errors
   outnumber fixes by more than chance?
3. **Correct for the search** with Tarone's method, as ``prediction-diff slices`` does. Most
   of the thousands of neighbourhoods contain too few changed answers to ever
   be significant, so they do not dilute the correction.
4. **Merge** overlapping findings: a reported group is dropped when more than
   half of it lies in a stronger reported group.

Each reported group comes with the words that set it apart, its most common
expected labels and example new errors, so a person can name it. Intervals are
Tango score intervals at the familywise level.

Text inputs are embedded with TF-IDF over words and character n-grams reduced
by a truncated SVD: deterministic, no model download. Better embeddings (a
sentence encoder, an image model, the classifier's own penultimate layer) can
be passed in instead, as a CSV of ``case_id`` plus numeric columns.

Requires NumPy (``pip install prediction-diff[discover]``).
Cases are treated as independent; near-duplicate inputs make results too
optimistic.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from prediction_diff.flip_metrics import paired_difference_interval
from prediction_diff.slice_finder import _upper_tail, tarone_threshold

DEFAULT_ALPHA = 0.05
DEFAULT_MIN_SIZE = 15
KMEANS_SIZES = (8, 16, 32, 64, 128)
NEIGHBOURHOOD_SIZES = (15, 25, 40)
WORD = re.compile(r"[a-z0-9']+")


def _numpy():
    try:
        import numpy
    except ImportError as error:  # pragma: no cover - exercised only without numpy
        raise SystemExit(
            "prediction-diff discover needs NumPy: pip install 'prediction-diff[discover]'"
        ) from error
    return numpy


# ---------------------------------------------------------------- embeddings


def _word_tokens(text: str) -> list[str]:
    words = WORD.findall(text.lower())
    return words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]


def _char_tokens(text: str) -> list[str]:
    out = []
    for word in WORD.findall(text.lower()):
        padded = f" {word} "
        for n in (3, 4, 5):
            out += [f"#{padded[i : i + n]}" for i in range(len(padded) - n + 1)]
    return out


def text_embeddings(texts: Sequence[str], dims: int = 128, seed: int = 0):
    """TF-IDF (word 1-2 grams and character 3-5 grams, sublinear tf) reduced by SVD.

    Returns a (len(texts), dims) array of unit-length rows. Deterministic for a seed.
    """
    np = _numpy()
    docs = [Counter(_word_tokens(t) + _char_tokens(t)) for t in texts]
    df = Counter(token for doc in docs for token in doc)
    vocab = {token: i for i, token in enumerate(sorted(t for t, c in df.items() if c >= 2))}
    if not vocab:
        raise ValueError("texts share no tokens; cannot embed")
    n = len(texts)
    idf = np.zeros(len(vocab))
    for token, j in vocab.items():
        idf[j] = math.log((1 + n) / (1 + df[token])) + 1.0
    matrix = np.zeros((n, len(vocab)))
    for i, doc in enumerate(docs):
        for token, count in doc.items():
            j = vocab.get(token)
            if j is not None:
                matrix[i, j] = (1.0 + math.log(count)) * idf[j]
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
    dims = min(dims, n - 1, len(vocab) - 1)
    rng = np.random.default_rng(seed)
    # Randomised range finder with two power iterations (Halko et al., SIAM Review 2011).
    sketch = matrix @ rng.standard_normal((len(vocab), dims + 10))
    for _ in range(2):
        sketch, _ = np.linalg.qr(sketch)
        sketch = matrix @ (matrix.T @ sketch)
    basis, _ = np.linalg.qr(sketch)
    u, s, _ = np.linalg.svd(basis.T @ matrix, full_matrices=False)
    reduced = (basis @ u[:, :dims]) * s[:dims]
    signs = np.sign(reduced[np.argmax(np.abs(reduced), axis=0), range(dims)])
    reduced *= np.where(signs == 0, 1.0, signs)
    return reduced / np.maximum(np.linalg.norm(reduced, axis=1, keepdims=True), 1e-12)


def _unit_rows(vectors):
    np = _numpy()
    vectors = np.asarray(vectors, dtype=float)
    if vectors.ndim != 2 or not np.isfinite(vectors).all():
        raise ValueError("embeddings must be a finite two-dimensional array")
    vectors = vectors - vectors.mean(axis=0)
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


# -------------------------------------------------------------------- groups


def _spherical_kmeans(points, k: int, seed: int, iterations: int = 50):
    np = _numpy()
    rng = np.random.default_rng(seed)
    # k-means++ seeding on cosine distance.
    centres = [points[rng.integers(len(points))]]
    for _ in range(1, k):
        distance = 1.0 - np.max(points @ np.array(centres).T, axis=1)
        distance = np.clip(distance, 0.0, None) ** 2
        total = distance.sum()
        pick = (
            rng.integers(len(points)) if total <= 0 else rng.choice(len(points), p=distance / total)
        )
        centres.append(points[pick])
    centres = np.array(centres)
    for _ in range(iterations):
        labels = np.argmax(points @ centres.T, axis=1)
        updated = centres.copy()
        for j in range(k):
            members = points[labels == j]
            if len(members):
                mean = members.sum(axis=0)
                updated[j] = mean / max(np.linalg.norm(mean), 1e-12)
        if np.allclose(updated, centres):
            break
        centres = updated
    return np.argmax(points @ centres.T, axis=1)


def embedding_groups(
    points,
    *,
    min_size: int = DEFAULT_MIN_SIZE,
    seed: int = 0,
    cluster_sizes: Sequence[int] = KMEANS_SIZES,
    neighbourhood_sizes: Sequence[int] = NEIGHBOURHOOD_SIZES,
    names: Sequence[str] | None = None,
) -> list[tuple[str, frozenset[int]]]:
    """Candidate groups (label, row indices) built from the embedding alone."""
    np = _numpy()
    n = len(points)
    seen: dict[frozenset[int], str] = {}
    for k in cluster_sizes:
        if n < 2 * k:
            continue
        labels = _spherical_kmeans(points, k, seed + k)
        for j in range(k):
            members = frozenset(np.flatnonzero(labels == j).tolist())
            if len(members) >= min_size:
                seen.setdefault(members, f"cluster {j + 1} of {k}")
    similarity = points @ points.T
    for m in neighbourhood_sizes:
        if m < min_size or m >= n:
            continue
        for i in range(n):
            row = similarity[i]
            threshold = np.partition(row, -m)[-m]
            members = frozenset(np.flatnonzero(row >= threshold).tolist())
            centre = names[i] if names is not None else str(i)
            seen.setdefault(members, f"{m} inputs most similar to case {centre}")
    return [(label, members) for members, label in seen.items()]


# --------------------------------------------------------------- description


def _describe(member_ids, all_ids, texts, expected, negative_ids, centre_scores, limit=6):
    words = {case: set(WORD.findall(texts[case].lower())) for case in all_ids} if texts else {}
    terms = []
    if texts:
        inside = Counter(w for case in member_ids for w in words[case])
        outside = Counter(w for case in all_ids if case not in member_ids for w in words[case])
        n_in, n_out = len(member_ids), len(all_ids) - len(member_ids)
        scored = []
        for word, count in inside.items():
            if count < 3:
                continue
            share_in = (count + 0.5) / (n_in + 1)
            share_out = (outside[word] + 0.5) / (n_out + 1)
            scored.append((math.log(share_in / share_out), count, word))
        scored.sort(reverse=True)
        terms = [
            {"term": w, "share_in_group": c / n_in, "share_elsewhere": outside[w] / max(n_out, 1)}
            for _, c, w in scored[:limit]
        ]
    labels = Counter(expected[case] for case in member_ids).most_common(3)
    errors = sorted(
        (case for case in member_ids if case in negative_ids), key=lambda c: -centre_scores[c]
    )
    return {
        "distinctive_words": terms,
        "common_expected_labels": [{"label": k, "cases": v} for k, v in labels],
        "example_new_errors": [
            {"case_id": case, **({"text": texts[case]} if texts else {})} for case in errors[:3]
        ],
    }


# ---------------------------------------------------------------------- main


def discover_regressed_groups(
    expected: Mapping[str, str],
    baseline: Mapping[str, str],
    candidate: Mapping[str, str],
    embeddings: Mapping[str, Sequence[float]] | None = None,
    texts: Mapping[str, str] | None = None,
    *,
    alpha: float = DEFAULT_ALPHA,
    min_size: int = DEFAULT_MIN_SIZE,
    seed: int = 0,
) -> dict:
    """Groups of similar inputs where the candidate is shown less accurate than the baseline."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie strictly between 0 and 1")
    if set(baseline) != set(expected) or set(candidate) != set(expected):
        raise ValueError("both releases must predict exactly the evaluation cases")
    ids = sorted(expected)
    if embeddings is not None:
        missing = [case for case in ids if case not in embeddings]
        if missing:
            raise ValueError(f"embeddings lack {len(missing)} evaluation cases")
        points = _unit_rows([embeddings[case] for case in ids])
        source = "supplied embeddings"
    elif texts is not None:
        missing = [case for case in ids if case not in texts]
        if missing:
            raise ValueError(f"texts lack {len(missing)} evaluation cases")
        points = _unit_rows(text_embeddings([texts[case] for case in ids], seed=seed))
        source = "TF-IDF word and character n-grams, 128-dimensional SVD"
    else:
        raise ValueError("pass embeddings or texts")
    negative = [baseline[c] == expected[c] and candidate[c] != expected[c] for c in ids]
    positive = [baseline[c] != expected[c] and candidate[c] == expected[c] for c in ids]
    neg_rows = {i for i, flag in enumerate(negative) if flag}
    pos_rows = {i for i, flag in enumerate(positive) if flag}
    groups = embedding_groups(points, min_size=min_size, seed=seed, names=ids)
    counted = [
        (label, members, len(members & neg_rows), len(members & pos_rows))
        for label, members in groups
    ]
    threshold, correction = tarone_threshold([n + p for _, _, n, p in counted], alpha)
    confidence = 1.0 - 2.0 * alpha / correction
    significant = []
    for label, members, n_neg, n_pos in counted:
        changed = n_neg + n_pos
        if changed == 0 or 0.5**changed > threshold:
            continue
        p_value = _upper_tail(n_neg, changed)
        if p_value <= threshold:
            significant.append((p_value, -(n_neg - n_pos), label, members, n_neg, n_pos))
    significant.sort(key=lambda item: (item[0], item[1], item[2]))
    kept: list[tuple] = []
    for item in significant:
        members = item[3]
        if any(len(members & other[3]) > 0.5 * len(members) for other in kept):
            continue
        kept.append(item)
    negative_ids = {ids[i] for i in neg_rows}
    found = []
    for p_value, _, label, members, n_neg, n_pos in kept:
        member_ids = [ids[i] for i in sorted(members)]
        size = len(member_ids)
        correct_before = sum(baseline[c] == expected[c] for c in member_ids)
        low, high = paired_difference_interval(n_neg, n_pos, size, confidence)
        centre = points[sorted(members)].mean(axis=0)
        scores = dict(zip(ids, (points @ centre).tolist(), strict=True))
        found.append(
            {
                "group": label,
                "cases": size,
                "negative_flips": n_neg,
                "positive_flips": n_pos,
                "baseline_accuracy": correct_before / size,
                "candidate_accuracy": (correct_before - n_neg + n_pos) / size,
                "accuracy_change": (n_pos - n_neg) / size,
                "accuracy_change_interval": [low, high],
                "p_value": p_value,
                "negative_flip_ids": sorted(set(member_ids) & negative_ids),
                "case_ids": member_ids,
                **_describe(set(member_ids), ids, texts, expected, negative_ids, scores),
            }
        )
    return {
        "method": (
            "groups of similar inputs built from the embedding alone (k-means cells and "
            "nearest-neighbour sets); exact one-sided McNemar per group, Tarone familywise "
            "correction; overlapping findings merged"
        ),
        "embedding": source,
        "alpha": alpha,
        "min_size": min_size,
        "seed": seed,
        "case_count": len(ids),
        "negative_flips": len(neg_rows),
        "positive_flips": len(pos_rows),
        "groups_enumerated": len(groups),
        "groups_testable": correction,
        "p_value_threshold": threshold,
        "interval_confidence": confidence,
        "regressed_groups": found,
    }


# ------------------------------------------------------------------------ io


def parse_texts(content: bytes, name: str) -> dict[str, str]:
    """A CSV with case_id and text columns, or JSON {case_id: text | {"text": ...}}."""
    if name.endswith(".json"):
        data = json.loads(content)
        return {k: v["text"] if isinstance(v, dict) else str(v) for k, v in data.items()}
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames or not {"case_id", "text"} <= set(reader.fieldnames):
        raise ValueError("texts CSV requires case_id and text columns")
    return {row["case_id"]: row["text"] for row in reader}


def parse_embeddings(content: bytes) -> dict[str, list[float]]:
    """A CSV with a case_id column and one numeric column per embedding dimension."""
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    header = next(reader, None)
    if not header or header[0] != "case_id" or len(header) < 2:
        raise ValueError("embeddings CSV must start with a case_id column")
    out = {}
    for row in reader:
        if len(row) != len(header):
            raise ValueError(f"embedding row for {row[:1]} has the wrong number of values")
        out[row[0]] = [float(v) for v in row[1:]]
    return out


def markdown_summary(result: dict, limit: int = 10) -> str:
    """A short Markdown table, suitable for a pull request or CI job summary."""
    groups = result["regressed_groups"]
    lines = [
        "### Groups of similar inputs that got worse",
        "",
        f"Searched {result['groups_enumerated']} groups of similar inputs "
        f"({result['embedding']}); familywise error held at {result['alpha']:g}.",
        "",
    ]
    if not groups:
        lines.append("No group of similar inputs is shown to have lost accuracy.")
        return "\n".join(lines) + "\n"
    # With pass or fail outcomes every case expects the same value; the column says nothing.
    show_labels = len({x["label"] for g in groups for x in g["common_expected_labels"]}) > 1
    label_head, label_rule = ("| Common labels ", "| --- ") if show_labels else ("", "")
    lines += [
        f"| Group (distinctive words) {label_head}| Cases | New errors | Fixed "
        "| Change (interval) |",
        f"| --- {label_rule}| ---: | ---: | ---: | --- |",
    ]
    for g in groups[:limit]:
        words = ", ".join(t["term"] for t in g["distinctive_words"][:4]) or g["group"]
        labels = ", ".join(x["label"] for x in g["common_expected_labels"][:2])
        label_cell = f"| {labels.replace('|', '/')} " if show_labels else ""
        low, high = g["accuracy_change_interval"]
        lines.append(
            f"| {words.replace('|', '/')} {label_cell}| {g['cases']} "
            f"| {g['negative_flips']} | {g['positive_flips']} "
            f"| {g['accuracy_change'] * 100:+.1f} pts ({low * 100:+.1f} to {high * 100:+.1f}) |"
        )
    if len(groups) > limit:
        lines.append(f"\n{len(groups) - limit} more in the JSON output.")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from prediction_diff.input_errors import load_labels, read_bytes, within
    from prediction_diff.input_errors import report as report_error

    parser = argparse.ArgumentParser(
        prog="prediction-diff discover",
        description="Find groups of similar inputs where the candidate release lost accuracy.",
        epilog="Exit status: 0 on success, 1 with --fail-on-regression when a group is "
        "found, 2 for input errors.",
    )
    parser.add_argument("policy", type=Path, help="Policy JSON with the expected labels")
    parser.add_argument("predictions", type=Path, help="Long-form prediction CSV")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--texts", type=Path, metavar="FILE", help="CSV (case_id,text) or JSON of input texts"
    )
    source.add_argument(
        "--embeddings", type=Path, metavar="FILE", help="CSV of case_id plus embedding columns"
    )
    parser.add_argument(
        "--describe-texts",
        type=Path,
        metavar="FILE",
        help="Texts for describing groups found from embeddings",
    )
    parser.add_argument(
        "--candidate", default="candidate", help="Release to compare (default: candidate)"
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=DEFAULT_ALPHA,
        help=f"Familywise error rate for the whole search (default: {DEFAULT_ALPHA})",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=DEFAULT_MIN_SIZE,
        help=f"Smallest group size to test, in cases (default: {DEFAULT_MIN_SIZE})",
    )
    parser.add_argument(
        "--seed", type=int, default=0, help="Random seed for the clustering (default: 0)"
    )
    parser.add_argument(
        "--json", type=Path, metavar="FILE", help="Write the full result as JSON to this file"
    )
    parser.add_argument(
        "--markdown", type=Path, metavar="FILE", help="Write the Markdown summary to this file"
    )
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit 1 when any group is shown to have lost accuracy",
    )
    args = parser.parse_args(argv)
    try:
        expected, base, cand = load_labels(args.policy, args.predictions, args.candidate)
        texts = (
            within(args.texts, parse_texts, read_bytes(args.texts), args.texts.name)
            if args.texts
            else None
        )
        if args.describe_texts:
            texts_for_words = within(
                args.describe_texts,
                parse_texts,
                read_bytes(args.describe_texts),
                args.describe_texts.name,
            )
        else:
            texts_for_words = texts
        embeddings = (
            within(args.embeddings, parse_embeddings, read_bytes(args.embeddings))
            if args.embeddings
            else None
        )
        result = discover_regressed_groups(
            expected,
            base,
            cand,
            embeddings,
            texts if embeddings is None else None,
            alpha=args.alpha,
            min_size=args.min_size,
            seed=args.seed,
        )
        if texts_for_words and embeddings is not None:
            ids = sorted(expected)
            negative_ids = {c for c in ids if base[c] == expected[c] and cand[c] != expected[c]}
            for group in result["regressed_groups"]:
                described = _describe(
                    set(group["case_ids"]),
                    ids,
                    texts_for_words,
                    expected,
                    negative_ids,
                    {c: 0.0 for c in ids},
                )
                group.update(described)
    except (OSError, ValueError, KeyError) as error:
        return report_error("discover", error)
    summary = markdown_summary(result)
    if args.json:
        args.json.write_text(json.dumps(result, indent=1) + "\n")
    if args.markdown:
        args.markdown.write_text(summary)
    print(summary, end="")
    return 1 if args.fail_on_regression and result["regressed_groups"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
