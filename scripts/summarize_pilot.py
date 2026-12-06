import csv
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
CONDITIONS = {"without_rag": "Without RAG", "with_rag": "With RAG"}
GRADES = {"correct", "partial", "incorrect"}


def rate(outcomes):
    return round(100 * mean(outcomes), 2)


def main():
    questions = json.loads((ROOT / "data/pilot_questions.json").read_text())
    with (RESULTS / "pilot_review.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    reviews = {row["id"]: row for row in rows}
    ids = {qid for qid, *_ in questions}
    if len(reviews) != len(rows) or set(reviews) != ids:
        raise ValueError("The review sheet must cover every question exactly once.")
    predictions = {}
    for line in (RESULTS / "pilot_predictions.jsonl").read_text().splitlines():
        row = json.loads(line)
        key = (row["id"], row["rep"], row["condition"])
        if key in predictions:
            raise ValueError(f"Duplicated measurement: {key}")
        predictions[key] = row
    expected = {(qid, rep, condition) for qid in ids for rep in range(1, 4)
                for condition in CONDITIONS}
    if set(predictions) != expected:
        raise ValueError(f"Expected {len(expected)} measurements, found {len(predictions)}.")

    metrics, group_accuracy, details, errors = {}, [], [], []
    for condition, label in CONDITIONS.items():
        grades = {}
        unsupported = {}
        for qid, question, reference, sources in questions:
            review = reviews[qid]
            grade, claim = review[f"{condition}_grade"], review[f"{condition}_unsupported"]
            if grade not in GRADES or claim not in {"yes", "no"}:
                raise ValueError(f"Invalid grade or claim flag: {qid}, {label}")
            grades[qid] = grade
            unsupported[qid] = claim == "yes"
            first = predictions[qid, 1, condition]
            details.append({
                "ID": qid, "Condition": label, "Grade": grade,
                "Unsupported claim": claim, "Question": question,
                "First answer": first["text"], "Reference": reference,
                "Reference passages": ", ".join(sources),
                "Retrieved passages": ", ".join(first["retrieved"]),
                "Review note": review[f"{condition}_note"],
            })
        times = [row["seconds"] for key, row in predictions.items() if key[2] == condition]
        metrics[condition] = {
            "accuracy_pct": rate(grade == "correct" for grade in grades.values()),
            "unsupported_pct": rate(unsupported.values()),
            "latency_mean_s": round(mean(times), 4),
            "latency_median_s": round(median(times), 4),
            "fully_correct_count": sum(grade == "correct" for grade in grades.values()),
            "unsupported_count": sum(unsupported.values()),
        }
        for prefix, category in (("S", "Single-section"), ("C", "Cross-section")):
            group_accuracy.append({
                "category": category, "condition": label,
                "accuracy_pct": rate(g == "correct" for qid, g in grades.items() if qid.startswith(prefix)),
            })
        errors.append(
            f"{label} · {sum(g == 'partial' for g in grades.values())} partially correct, "
            f"{sum(g == 'incorrect' for g in grades.values())} incorrect."
        )
    summary = {
        "status": "demo_review_complete",
        "question_count": len(questions), "generation_count": len(predictions),
        "reviewed_answer_count": len(details),
        "conditions": metrics, "accuracy_by_category": group_accuracy,
        "details": sorted(details, key=lambda row: (row["ID"][0] == "C", row["ID"], row["Condition"])),
        "error_patterns": errors,
    }
    target = RESULTS / "summary.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)
    print(json.dumps({"conditions": metrics, "accuracy_by_category": group_accuracy}, indent=2))


if __name__ == "__main__":
    main()
