# Industrial Maintenance Assistant

A Research Seminar prototype for comparing the same local language model with and without access to the official UR5e SW 5.24 manual. The comparison supports a decision about a technician-supervised pilot.

## Run with Docker Desktop

Keep the Ollama app running on the Mac with `qwen3.5:4b` and `nomic-embed-text:latest` available. From this repository:

```sh
docker compose up -d --build
```

Open [http://localhost:8501](http://localhost:8501). The dashboard calls Ollama through Docker Desktop's `host.docker.internal` address, using the models already installed on the Mac. The published dashboard port is limited to loopback.

On the first start without an index, the container fetches the five official manual sections and generates embeddings. The index is saved in `data/index.json` on the Mac so it survives container rebuilds. Put evaluation output in `results/summary.json` on the Mac. The dashboard reads that directory through a read-only mount.

```sh
docker compose ps
docker compose logs -f dashboard
docker compose down
```

To refresh the index or regenerate it after changing the embedding model:

```sh
docker compose run --rm --no-deps dashboard python maintenance.py
```

If port 8501 is already occupied, use `UR5E_DASHBOARD_PORT=8502 docker compose up -d` and open port 8502. If the container cannot reach Ollama, check that Ollama is running and inspect `docker compose logs dashboard`. Overrides can be set in the shell or a local `.env` file.

## Run directly with Python

Start Ollama with `qwen3.5:4b` and `nomic-embed-text:latest` available, then run these commands from this repository:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python maintenance.py
python -m streamlit run app.py
```

`maintenance.py` downloads five allowlisted English manual sections, preserves tables and warnings as retrieval passages, and builds the local index. Set `UR5E_CHAT_MODEL`, `UR5E_EMBED_MODEL`, or `UR5E_OLLAMA_URL` to override the defaults. Rebuild the index when changing the embedding model.

Live comparisons are sequential, with independent requests and the same model settings. RAG timing includes search and generation. These interactive timings are examples, not controlled benchmark measurements.

## Connect the pilot benchmark

### Classroom demo

The fixed demo set in `data/pilot_questions.json` contains 15 single-section and 15 cross-section questions, with reference answers and manual passage IDs. The runner passes only the question and, in the RAG condition, retrieved manual context. It warms up both conditions, balances their order, and saves each completed response. All three repetitions contribute to timing. Only the first repetition is graded.

```sh
docker compose run --rm --no-deps \
  -v ./scripts:/app/scripts:ro -v ./results:/app/pilot-out \
  -e UR5E_PILOT_OUTPUT=/app/pilot-out/pilot_predictions.jsonl \
  dashboard python scripts/run_pilot.py
python3 scripts/summarize_pilot.py
```

`results/pilot_review.csv` records a single AI-assisted review against the manual. A correct answer covers all required facts without contradicting them, a partial answer covers some, and an incorrect answer supplies no creditable answer. A separate unsupported-claim flag records technical assertions that lack support in the corpus. `summarize_pilot.py` combines these labels and raw timings to create the dashboard's `demo_review_complete` summary. The demo review is not an independent two-person evaluation.

### Independently reviewed pilot

Add the reconciled results to `results/summary.json` after human review. The dashboard reads this contract:

- `status` must be `human_review_complete`.
- `conditions` contains `without_rag` and `with_rag`. Each has numeric `accuracy_pct`, `latency_median_s`, `latency_mean_s`, and `unsupported_pct`.
- Optional `accuracy_by_category` is an array of objects with `category`, `condition` (display label `Without RAG` or `With RAG`), and `accuracy_pct`.
- Optional `error_patterns` contains display strings. Optional `details` contains benchmark rows suitable for display as a table.

An optional `data/verified_references.json` maps exact question text to manually verified reference answers. References appear after generation and are never passed to Ollama or indexed. Live comparison and the source browser work independently of benchmark results.

Presentation captures are in `screenshots/`. Use the completed Research Results capture for slides after the demo report has been generated.

In the dashboard, open **Research Results → Overview** for statistics or **Answer Review** to compare the first pair for a benchmark question. Review cards show the answer, grade, unsupported-claim flag, and note. Expand a manual passage to read the retrieved text and open its original source.

The **Knowledge Base** table lists indexed passages with their manual section, topic and source link. Use the search field to filter the table and **Read a full passage** to open the indexed text.

## Author

**Ta Anh Tuan**

Course: M513 – Research Seminar
