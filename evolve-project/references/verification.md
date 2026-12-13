# Prove the result

## Fix the claim before implementation

Choose the entry point, representative input, expected observable change and at least one behavior to preserve. For substantive changes, add a counterexample that exposes a plausible wrong solution. Capture the baseline on the original version. Compare like inputs and conditions after the change. If a baseline is missing, state the limit rather than inventing a comparison. Do not relax the criteria after seeing results.

## Match proof to the change

- **L3 — actual execution.** Default minimum for substantive behavior. Run the changed path from the public entry, inspect the outcome and check affected old behavior. A build, code inspection or internal unit test alone is insufficient.
- **L4 — independent black-box acceptance.** For important features or milestones, require L3 plus independent validation before acceptance. Use an independently prepared checker or an authorized separate evaluator. Supply only the frozen contract, entry instructions and runnable artifact, not implementation details or developer conclusions. Keep the independent checker and unseen cases outside the implementation workspace. Cover normal use, adverse inputs and regressions on the integrated version. Self-tests or a change of persona cannot establish independence.

Choose only the applicable observations:

| Deliverable | What to exercise and retain |
| --- | --- |
| Web | Complete the flow in a real browser at representative sizes. Capture before/after views and observable effects, including relevant empty, error and recovery states. |
| Desktop | Launch on the target platform, perform the key action, inspect actual output and restart to check persistence. Test any claimed installer separately. |
| Open-source tool | Run a documented example in isolation. Check exact output, invalid input, failure status and compatibility with prior usage. |
| Skill | Try representative triggering and non-triggering requests on the target host; inspect actual actions and results. |
| Algorithm | Explain the correctness argument; compare edge cases against an independent oracle or use a reproducible benchmark for performance claims. |
| Documentation only | Inspect the delivered artifact, links and applicable examples; do not start an unrelated application. |

## Reuse and report evidence

Tie expected and observed results to the tested revision and local changes, environment, inputs, check method, independence and evidence location. Reuse only when coverage still applies and relevant code, dependencies, configuration and conditions are unchanged. Rerun affected or uncertain checks, including interactions after integration.

Mark a contradicted claim **failed**; fix locally and retest. Mark missing required proof **unverified**, isolate the result and continue only independent work. Report a technical pass only for a reproducible improvement with all applicable checks passed and no blocking regression.

Hand off the entry point, reproduction steps, before/after evidence, preserved behavior, gaps, risks, dependencies and rollback path. Report user acceptance, formal integration and release separately from technical results.
