# Targeted validation repair

For a parsed, unaccepted answer in the manual AI workflow, the validation screen now offers **Repair only the failing cases**.

1. Use **Fix safe formatting locally** for unambiguous CP label formatting or repeated identical TCM marks. No missing step, expected result, or business value is synthesized.
2. Select a group of up to five failing case IDs, or Story coverage/TCM metadata. Use **Prepare / edit selected JSON** to edit locally or **Download targeted AI prompt** to use an approved AI. Attach any required original files that the web cannot read.
3. Import `targeted-repair.json` (or paste its content), then choose **Apply and revalidate**. The repair must match the current request, original answer and sources. It must reduce blocking findings without introducing new ones, and retain previous valid IDs, paired checkpoints and TCM marks. Other cases are unchanged.
4. Repeat only for remaining problems. Use the full-answer repair for malformed JSON, duplicate IDs, missing Story/case IDs, or genuinely new scenarios that cannot be expressed by the targeted repair.
5. The ordinary validation and human approval still apply. Where business evidence remains unresolved, use the clearly labelled draft export rather than pretending that the result is validated.

The automatic evidence matcher compares explicit outcome rules in their own source context, recognizes standard Verify/Check and location prefixes, and does not interpret different API contracts as automatically conflicting. Real contradictions within a source still block. The matcher is limited; QA must review the original Story/spec.

No source content is sent automatically by this workflow. Targeted requests contain original evidence for the selected Story and the selected case/metadata context; use only a company-approved AI.

Regression: `python tests/qa_targeted_validation_repair.py` (synthetic browser fixtures, no live AI/Jira).
