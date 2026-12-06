import argparse
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maintenance import ROOT, answer, load_index

QUESTIONS = ROOT / "data" / "pilot_questions.json"
OUTPUT = Path(os.getenv("UR5E_PILOT_OUTPUT", ROOT / "results" / "pilot_predictions.jsonl"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    questions = json.loads(QUESTIONS.read_text())
    index = load_index()
    if not index:
        raise SystemExit("Prepare the official manual index first.")
    by_id = {chunk["id"]: chunk["section"] for chunk in index["chunks"]}
    assert len(questions) == 30 and len({row[0] for row in questions}) == 30
    for qid, _, _, sources in questions:
        sections = {by_id[source] for source in sources}
        assert len(sections) == (1 if qid.startswith("S") else 2), qid
    OUTPUT.parent.mkdir(exist_ok=True)
    present = set()
    if OUTPUT.exists():
        present = {
            (row["id"], row["rep"], row["condition"])
            for line in OUTPUT.read_text().splitlines()
            if (row := json.loads(line)).get("text")
        }
    if len(present) == len(questions) * 2 * args.repetitions:
        print("Pilot answers already complete.")
        return
    for context in (None, index):
        answer("What equipment model is being discussed?", context)
    with OUTPUT.open("a", encoding="utf-8") as file:
        for rep in range(1, args.repetitions + 1):
            ordered = list(questions)
            random.Random(2026 + rep).shuffle(ordered)
            for position, (qid, question, _, _) in enumerate(ordered):
                order = (False, True) if (position + rep) % 2 else (True, False)
                for rag in order:
                    condition = "with_rag" if rag else "without_rag"
                    key = (qid, rep, condition)
                    if key in present:
                        continue
                    result = answer(question, index if rag else None)
                    row = dict(id=qid, rep=rep, condition=condition, text=result["text"],
                               seconds=result["seconds"],
                               retrieved=[chunk["id"] for chunk in result["sources"]])
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                    file.flush()
                    print(f"{qid} run {rep} {condition}: {row['seconds']:.2f} s", flush=True)


if __name__ == "__main__":
    main()
