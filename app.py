import json
from html import escape
from textwrap import shorten

import altair as alt
import pandas as pd
import requests
import streamlit as st

from maintenance import MANUAL, MODEL, ROOT, answer, load_index

st.set_page_config(page_title="UR5e Maintenance Assistant", layout="wide")

st.html("""
<style>
[data-testid="stHeader"] {background: transparent;}
[data-testid="stAppDeployButton"], [data-testid="stToolbar"] {display: none;}
.block-container {max-width: 1320px; padding: 1.4rem 2.4rem 1.5rem;}
[data-testid="stVerticalBlock"] {gap: .65rem;}
.hero {background: #102b40; color: #fff; padding: 18px 26px; border-radius: 17px;
       border-left: 5px solid #45c7ad; margin-bottom: 4px;}
.hero small {color: #9ce8d9; font-size: .79rem; letter-spacing: .13em; font-weight: 700;}
.hero h1 {color: #fff; font-size: 2.25rem; padding: .25rem 0; margin: 0;}
.hero p {color: #d3e2ec; margin: 4px 0 0;}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlockBorderWrapper"] > div {background: #fff; border-color: #dbe5ed; border-radius: 12px;}
[data-testid="stMetricValue"] {font-size: 1.7rem;}
[role="tab"] p {font-size: .98rem; font-weight: 650;}
.label {font-weight: 750; font-size: 1.15rem; color: #52677e;}
.label.rag {color: #00766d;}
.review-question {text-align: center; padding: 18px 24px; background: #e7f2f4;
                  border: 1px solid #cfe2e7; border-radius: 14px;}
.review-question small {color: #30566a; font-size: .82rem; font-weight: 700;}
.review-question h2 {font-size: clamp(1.35rem, 3vw, 1.8rem); padding: .35rem 0 0; margin: 0;}
.review-heading {font-size: 1.35rem; font-weight: 750; color: #415974;
                 padding-bottom: .35rem; border-bottom: 3px solid #8296ad;}
.review-heading.rag {color: #006a62; border-color: #12a08c;}
.review-tags {display: flex; flex-wrap: wrap; gap: .45rem;}
.review-tag {border-radius: 6px; padding: .26rem .55rem; font-size: .9rem; font-weight: 650;
             background: #edf2f7; color: #344a62;}
.review-tag.good {background: #dff3ea; color: #15583b;}
.review-tag.partial {background: #fff0cf; color: #79500c;}
.review-tag.bad {background: #fce6e3; color: #8c3730;}
.review-note, .reference-card {padding: .8rem 1rem; border-radius: 9px;
                               font-size: 1.04rem; line-height: 1.45; overflow-wrap: anywhere;}
.review-note {background: #edf2f7;}
.reference-card {background: #e1f3eb; border-left: 4px solid #00766d;}
.review-note strong, .reference-card strong {display: block; margin-bottom: .24rem;}
[class*="st-key-review_"] [data-testid="stMarkdownContainer"] p,
[class*="st-key-review_"] [data-testid="stMarkdownContainer"] li {font-size: 1.12rem; line-height: 1.55;}
.review-excerpt {font: inherit; font-size: 1.03rem; line-height: 1.55;
                 white-space: pre-wrap; overflow-wrap: anywhere; margin: .4rem 0;}
.kb-table {overflow: auto; border: 1px solid #d5e0e9; border-radius: 12px; background: #fff;}
.kb-table table {border-collapse: collapse; width: 100%; min-width: 650px;}
.kb-table th, .kb-table td {text-align: left; padding: 14px 16px; font-size: 1rem; line-height: 1.4;}
.kb-table th {background: #102b40; color: #fff;}
.kb-table th:first-child, .kb-table td:first-child {white-space: nowrap;}
.kb-table td {border-bottom: 1px solid #e3ebf2; vertical-align: middle;}
.kb-table tr:last-child td {border-bottom: 0;}
.kb-table tbody tr:nth-child(even) {background: #f3f8fa;}
.kb-id {white-space: nowrap; color: #005b53; background: #e3f2ef;
        padding: .23rem .43rem; font-weight: 720; border-radius: 6px;}
.kb-source {white-space: nowrap; color: #006a62; font-weight: 680; text-decoration: underline;}
</style>
<div class="hero">
  <small>RESEARCH SEMINAR &nbsp; / &nbsp; UR5e · SW 5.24</small>
  <h1>Industrial Maintenance Assistant</h1>
  <p>Does access to the official manual improve answers enough to justify the extra response time?</p>
</div>
""")

EXAMPLES = {
    "Single section · Environmental specifications": "What is the UR5e ambient temperature range, and how can high temperatures affect performance?",
    "Cross section · Environmental specs and diagnostics": "What is the UR5e ambient temperature range, and what joint information can a technician see in the Log tab?",
    "Custom question": "",
}
LABELS = ["Without RAG", "With RAG"]
COLORS = ["#718399", "#00766d"]
SUMMARY = ROOT / "results" / "summary.json"
REFERENCES = ROOT / "data" / "verified_references.json"
PASSAGE_TOPICS = {
    "UR5E-001": ("Description | Any maintenance work", "Repair responsibilities and precautions before servicing"),
    "UR5E-002": ("Safety for Maintenance | Failure to leave space", "Control Box access and post-maintenance safety checks"),
    "UR5E-003": ("Description | As part of regular maintenance", "Cleaning agents and cleaning steps for the robot arm"),
    "UR5E-004": ("| Grease is an irritant", "Protective equipment and precautions for handling grease"),
    "UR5E-005": ("Robot Arm Inspection Plan | The table below", "Inspection checklist for cables, bolts and flat rings"),
    "UR5E-006": ("Inspection | Unmount any tool", "Tool and payload setup for the Freedrive inspection"),
    "UR5E-007": ("Description | The following warnings messages", "General warnings on mounting, safe operation and damaged equipment"),
    "UR5E-008": ("| Prolonged contact with the heat", "Cooling, handling and other environmental safety warnings"),
    "UR5E-009": ("Description | The Log tab displays", "Joint readings, log messages and severity levels"),
    "UR5E-010": ("Saving Error Reports | A detailed status report", "Error report retention, export and technical support files"),
    "UR5E-011": ("Robot type | UR5e", "Payload, reach, temperature range and IP rating"),
    "UR5E-012": ("Tool Communication | RS", "Control Box power supply and cable specifications"),
}


def show_answer(condition, result):
    with st.container(border=True):
        modifier = " rag" if condition == "With RAG" else ""
        st.html(f'<div class="label{modifier}">{condition}</div>')
        st.caption("Same model · Official manual search" if modifier else "Same model · No manual search")
        if result is None:
            st.markdown("Submit a question to see the answer.")
            return
        if "error" in result:
            st.error(result["error"])
            return
        st.metric("Response time", f'{result["seconds"]:.2f} s')
        st.markdown(result["text"])
        if modifier:
            st.caption("Retrieved manual sections")
            for title, url in dict.fromkeys((item["section"], item["url"]) for item in result["sources"]):
                st.markdown(f"- [{title}]({url})")


def compare(question, index):
    output = {}
    for label, context in zip(LABELS, [None, index]):
        try:
            output[label] = answer(question, context)
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as error:
            output[label] = {"error": str(error)}
    return output


def comparison_chart(rows, field, unit, maximum=None):
    data = pd.DataFrame([{"Condition": name, "Value": row[field]} for name, row in zip(LABELS, rows)])
    domain = [0, maximum] if maximum else None
    scale = alt.Scale(domain=domain, zero=True) if domain else alt.Scale(zero=True)
    graph = alt.Chart(data).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=44).encode(
        x=alt.X("Condition:N", title=None, sort=LABELS, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Value:Q", title=unit, scale=scale, axis=alt.Axis(tickCount=3)),
        color=alt.Color("Condition:N", scale=alt.Scale(domain=LABELS, range=COLORS), legend=None),
        tooltip=["Condition:N", alt.Tooltip("Value:Q", format=".2f")],
    )
    st.altair_chart(graph, width="stretch", height=126)


def read_summary():
    try:
        summary = json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else {}
        return summary if isinstance(summary, dict) else {}
    except (OSError, ValueError):
        return {}


def show_results(summary):
    status = summary.get("status")
    conditions = summary.get("conditions", {}) if status in {"human_review_complete", "demo_review_complete"} else {}
    rows = [conditions.get(key) if isinstance(conditions, dict) else None for key in ("without_rag", "with_rag")]
    fields = ("accuracy_pct", "latency_median_s", "latency_mean_s", "unsupported_pct")
    ready = all(isinstance(row, dict) and all(isinstance(row.get(field), (float, int)) for field in fields) for row in rows)
    if ready and status == "demo_review_complete":
        st.caption(
            f"Classroom demo · {summary['question_count']} questions · "
            f"{summary['generation_count']} timed runs · {summary['reviewed_answer_count']} answers reviewed by one AI reviewer against the manual"
        )
    else:
        st.caption("Pilot study · Planned sample of 30 questions · Paired comparison")
    metrics = [
        ("Answer accuracy", "accuracy_pct", "pp", "Fully correct answers"),
        ("Median response time", "latency_median_s", "s", "From question to complete answer"),
        ("Unsupported claims", "unsupported_pct", "pp", "Answers containing at least one unsupported claim"),
    ]
    for column, (name, field, unit, hint) in zip(st.columns(3), metrics):
        with column, st.container(border=True):
            delta = f"{rows[1][field] - rows[0][field]:+.1f} {unit}" if ready else "Pending"
            st.metric(name, delta, help=hint)
            if ready:
                suffix = "%" if unit == "pp" else " s"
                st.caption(f"Without RAG {rows[0][field]:.1f}{suffix} · With RAG {rows[1][field]:.1f}{suffix}")
            else:
                st.caption(hint)
    if not ready:
        st.info("Pilot results are pending. Charts will appear after the benchmark and human review are complete.")
    else:
        for column, (_, field, unit, _) in zip(st.columns(3), metrics):
            with column:
                comparison_chart(rows, field, "%" if unit == "pp" else "Seconds", 100 if unit == "pp" else None)
        st.caption(f"Mean response time · Without RAG {rows[0]['latency_mean_s']:.2f} s · With RAG {rows[1]['latency_mean_s']:.2f} s")
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("#### Accuracy by question type")
        groups = summary.get("accuracy_by_category", []) if ready else []
        if groups:
            chart = alt.Chart(pd.DataFrame(groups)).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                x=alt.X("category:N", title=None, sort=["Single-section", "Cross-section"], axis=alt.Axis(labelAngle=0)),
                xOffset="condition:N",
                y=alt.Y("accuracy_pct:Q", title="Fully correct (%)", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("condition:N", title=None, scale=alt.Scale(domain=LABELS, range=COLORS)),
                tooltip=["category:N", "condition:N", "accuracy_pct:Q"],
            )
            st.altair_chart(chart, width="stretch", height=158)
        else:
            st.markdown("**Single-section** · Evidence from one manual section")
            st.markdown("**Cross-section** · Evidence from multiple sections")
    with right, st.container(border=True):
        st.markdown("#### Business decision")
        st.markdown("Do gains in answer quality justify the extra time for a technician-supervised pilot?")
        if ready and status == "demo_review_complete":
            st.caption("These preliminary results reflect one manual, one model, and a single AI-assisted review.")
        else:
            st.caption("Use both quality measures and the response-time difference to inform the decision.")
    if ready and summary.get("error_patterns"):
        with st.expander("Error patterns"):
            for pattern in summary["error_patterns"]:
                st.markdown(f"- {pattern}")


def show_review_answer(condition, row):
    grades = {
        "correct": ("Correct", "good"),
        "partial": ("Partially correct", "partial"),
        "incorrect": ("Incorrect", "bad"),
    }
    grade, grade_style = grades.get(row.get("Grade"), ("Not graded", ""))
    claim = str(row.get("Unsupported claim", "")).lower()
    claim_label, claim_style = {
        "yes": ("Unsupported claim flagged", "bad"),
        "no": ("No unsupported claim flagged", "good"),
    }.get(claim, ("Claim review unavailable", ""))
    variant = " rag" if condition == "With RAG" else ""
    with st.container(border=True):
        st.html(f'<div class="review-heading{variant}">{condition}</div>')
        st.html(
            '<div class="review-tags">'
            f'<span class="review-tag {grade_style}">{grade}</span>'
            f'<span class="review-tag {claim_style}">{claim_label}</span></div>'
        )
        with st.container(key=f"review_{condition.replace(' ', '_').lower()}"):
            st.markdown(row.get("First answer") or "Answer unavailable.")
        note = escape(row.get("Review note") or "No review note recorded.")
        st.html(f'<div class="review-note"><strong>Review note</strong>{note}</div>')


def passage_ids(row, field):
    return [value.strip() for value in (row.get(field) or "").split(",") if value.strip()]


def show_answer_review(summary, index):
    pairs = {}
    for row in summary.get("details", []):
        if row.get("ID") and row.get("Condition") in LABELS:
            pairs.setdefault(row["ID"], {})[row["Condition"]] = row
    complete = [qid for qid, pair in pairs.items() if all(label in pair for label in LABELS)]
    if not complete:
        st.info("Paired answers will appear here after the benchmark review is available.")
        return

    st.caption("First benchmark run · Paired answers and review against the UR5e manual")
    selector, _ = st.columns([3, 1])
    with selector:
        qid = st.selectbox(
            "Benchmark question", complete,
            index=complete.index("S02") if "S02" in complete else 0,
            format_func=lambda value: f"{value} · {pairs[value]['With RAG']['Question']}",
        )
    rag = pairs[qid]["With RAG"]
    category = "Single-section" if qid.startswith("S") else "Cross-section" if qid.startswith("C") else "Benchmark question"
    st.html(
        f'<div class="review-question"><small>{escape(qid)} · {category}</small>'
        f'<h2>{escape(rag["Question"])}</h2></div>'
    )
    for column, condition in zip(st.columns(2), LABELS):
        with column:
            show_review_answer(condition, pairs[qid][condition])

    reference = escape(rag.get("Reference") or "Reference answer unavailable.")
    st.html(f'<div class="reference-card"><strong>Reference answer</strong>{reference}</div>')
    retrieved = passage_ids(rag, "Retrieved passages")
    expected = set(passage_ids(rag, "Reference passages"))
    chunks = {chunk["id"]: chunk for chunk in index["chunks"]} if index else {}
    st.markdown("#### Manual passages supplied to RAG")
    if not retrieved:
        st.caption("No retrieved passages were recorded for this answer.")
        return
    matched = sum(pid in expected for pid in retrieved)
    coverage = f" · {matched} of {len(expected)} reference passages retrieved" if expected else ""
    st.caption(f"{len(retrieved)} passages in retrieval order{coverage}. Open a passage to read the full text.")
    for rank, pid in enumerate(retrieved, 1):
        chunk = chunks.get(pid)
        section = chunk["section"] if chunk else "Manual text unavailable"
        marker = " · Reference evidence" if pid in expected else ""
        with st.expander(f"{rank}. {section} · {pid}{marker}"):
            if chunk:
                st.link_button("Open official source", chunk["url"])
                st.html(f'<pre class="review-excerpt">{escape(chunk["text"])}</pre>')
            else:
                st.caption("This passage ID was recorded in the benchmark, but its text is missing from the current index.")


def describe_passage(chunk):
    content = chunk["text"].partition("\n")[2].strip()
    prefix, topic = PASSAGE_TOPICS.get(chunk["id"], ("", ""))
    return topic if topic and content.startswith(prefix) else shorten(content, width=120, placeholder="…")


def show_knowledge_base(index):
    st.subheader("Knowledge Base · Official UR5e Manual")
    if not index:
        st.caption("Universal Robots · UR5e e-Series User Manual · SW 5.24 · English")
        st.link_button("Open the official manual", MANUAL)
        st.info("The manual passages will appear after the index is prepared.")
        return

    chunks = index["chunks"]
    sections = {chunk["section"] for chunk in chunks}
    st.markdown(f"**SW 5.24** · **{len(sections)} manual sections** · **{len(chunks)} indexed passages**")
    intro, source = st.columns([3, 1], vertical_alignment="center")
    with intro:
        st.caption("English user manual published by Universal Robots")
    with source:
        st.link_button("Open the official manual", MANUAL)
    query = st.text_input("Search passages", placeholder="Search by ID, section or topic").strip().casefold()
    visible = [
        chunk for chunk in chunks
        if any(query in value.casefold() for value in (chunk["id"], chunk["section"], chunk["text"], describe_passage(chunk)))
    ]
    if not visible:
        st.info("No passages match your search.")
        return
    table_rows = "".join(
        f'<tr><td><span class="kb-id">{escape(chunk["id"])}</span></td>'
        f'<td><strong>{escape(chunk["section"])}</strong></td>'
        f'<td>{escape(describe_passage(chunk))}</td>'
        f'<td><a class="kb-source" href="{escape(chunk["url"], quote=True)}" target="_blank" rel="noopener noreferrer" '
        f'aria-label="Open manual source for {escape(chunk["id"], quote=True)}">Open manual ↗</a></td></tr>'
        for chunk in visible
    )
    st.html(
        '<div class="kb-table"><table aria-label="Indexed manual passages"><thead><tr>'
        '<th scope="col">Passage ID</th><th scope="col">Manual section</th>'
        '<th scope="col">What it covers</th><th scope="col">Source</th></tr></thead>'
        f'<tbody>{table_rows}</tbody></table></div>'
    )
    by_id = {chunk["id"]: chunk for chunk in visible}
    selected = st.selectbox("Read a full passage", list(by_id), index=None, placeholder="Choose a passage ID",
                            format_func=lambda value: f"{value} · {describe_passage(by_id[value])}")
    if selected:
        chunk = by_id[selected]
        with st.container(border=True):
            st.markdown(f"#### {selected} · {chunk['section']}")
            st.link_button("Open official source", chunk["url"])
            st.html(f'<pre class="review-excerpt">{escape(chunk["text"])}</pre>')


index = load_index()
assistant_tab, results_tab, knowledge_tab = st.tabs(["Maintenance Assistant", "Research Results", "Knowledge Base"])

with assistant_tab:
    st.subheader("Compare answers")
    st.caption(f"Same language model in both conditions · {MODEL}")
    example = st.selectbox("Example question", list(EXAMPLES), label_visibility="collapsed")
    with st.form(f"question:{example}"):
        question = st.text_input("Maintenance question", EXAMPLES[example])
        submitted = st.form_submit_button("Compare answers", type="primary", disabled=index is None)
    if index is None:
        st.info("The official manual index is not ready. Run `python maintenance.py` to prepare it.")
    if submitted and question.strip():
        with st.spinner("Running the paired comparison…"):
            st.session_state["live_result"] = (question.strip(), compare(question.strip(), index))
    elif submitted:
        st.warning("Enter a maintenance question.")
    previous_question, pair = st.session_state.get("live_result", ("", {}))
    current_pair = pair if previous_question == question.strip() else {}
    for column, condition in zip(st.columns(2), LABELS):
        with column:
            show_answer(condition, current_pair.get(condition))
    if len(current_pair) == 2 and all("text" in result for result in current_pair.values()) and REFERENCES.exists():
        references = json.loads(REFERENCES.read_text(encoding="utf-8"))
        if reference := references.get(previous_question):
            with st.expander("Verified reference answer"):
                st.write(reference)
    st.caption("Research prototype · Confirm guidance against the official manual before maintenance.")

with results_tab:
    st.subheader("Research results")
    summary = read_summary()
    overview_tab, review_tab = st.tabs(["Overview", "Answer Review"])
    with overview_tab:
        show_results(summary)
    with review_tab:
        show_answer_review(summary, index)

with knowledge_tab:
    show_knowledge_base(index)
