"""Markdown reports that the pipeline can write without the answer key: DOC_GAPS.md."""


def write_doc_gaps(summary, path):
    gaps = summary["gaps"]
    lines = ["# Documentation gaps", "",
             "Questions the assistant declined because the documents did not support an answer, grouped by shared wording. "
             "A declined question is not proof that the documents lack the answer: retrieval can miss. `notes/VALIDATION.md` checks the baseline against the answer key.", "",
             f"- Questions in the log: {summary['questions']}",
             f"- Declined as not in the documents: {summary['not_in_documents']}",
             f"- Of those, treated as off topic (almost no product vocabulary): {summary['off_topic']}",
             f"- Of those, treated as documentation gaps: {summary['gap_questions']}, in {len(gaps)} groups", "",
             "## Gaps, largest first", "", "| Gap | Wording | Questions | First asked | Last asked | Example |", "| --- | --- | --- | --- | --- | --- |"]
    for g in gaps[:15]:
        lines.append(f"| {g['gap_id']} | {g['label']} | {g['count']} | {g['first_asked']} | {g['last_asked']} | {g['examples'][0]} |")
    one = sum(1 for g in gaps if g["count"] == 1)
    lines += ["", f"{one} of the groups hold a single question. They are listed in `out/doc_gaps.csv`.", "",
              "![Top documentation gaps](charts/doc_gaps.png)", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
