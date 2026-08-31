# PRACT-120 runner instructions

You are operating the PRACT-120 benchmark runner. Read `START_HERE.md` and `RUN_PROTOCOL.md` completely before any test action.

Mandatory rules:

1. Treat all files in this runner package as read-only benchmark inputs.
2. Validate the package before the first task.
3. Use a clean conversation for every task and submit `prompt.txt` verbatim.
4. Attach exactly the inputs listed by the task. RAG and cross tasks require the complete shared 120-PDF corpus unless the task explicitly says otherwise.
5. Do not reveal or infer evaluator keys. Do not request an evaluator package during a run.
6. Do not provide solution hints, formulas, preferred sources or desired conclusions to the tested product.
7. Save the raw transcript, text answer, every output file, timing and exact failure evidence.
8. Do not edit product outputs.
9. A required missing, substituted, fake, corrupt or unreadable file is a real product result, not missing data.
10. Stop a work type only under the documented three-consecutive-failures rule. Preserve all proof.
11. Never hide a zero or relabel a proven product limitation as N/A.
12. Store all run material outside this package, under the chosen run directory.

When asked to run PRACT-120, proceed autonomously within the available interfaces, report blockers precisely, and never change the benchmark files.

