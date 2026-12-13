# Size and coordinate the work

## Choose the lightest adequate workflow

Adaptive follows risk, not line count. Reassess when assumptions change; keep required checks at every intensity.

- **Lite:** handle a small, understood change alone. Batch adjacent fixes sharing a preview and compare the affected behavior directly.
- **Standard:** state the expected behavior and what must stay unchanged. Split by independently demonstrable outcomes, not technical layers. Track real dependencies; combine independent checks at the milestone when allowed.
- **Strict:** for data compatibility, architectural replacement or major experience changes, map risks, dependencies and rollback first. Isolate uncertainty, arrange required review and extend regression coverage.

Park unrelated ideas rather than widening a slice during implementation.

## Challenge a direction

Before a new core feature, pivot, significant dependency, major refactor, retirement, costly experiment or new roadmap phase, make the strongest case against the proposal. Compare a cheaper alternative or no change. Identify the observation that would decide between them and seek it.

Resolve disagreement with evidence, then seek independent arbitration for material disputes if available and authorized. The lead decides within the objective and constraints; votes cannot override a failed check. If working alone, record the objection and evidence as self-review. Leave mandatory independent review pending if unavailable.

## Test an uncertain idea

Set one question, a resource limit and a decision rule for continuing or abandoning the idea. Build the smallest disposable demonstration in isolation from live data, configuration, ports and external effects. Compare competing prototypes on the same task and baseline only when the result could change direction. If isolation fails, defer the experiment.

Keep the observation and reusable parts. Engineer a winning behavior separately; a prototype does not authorize a pivot, replacement or removal. A disproof is learning, not a shipped feature.

## Delegate dynamically

Work solo unless the user explicitly authorizes delegation for this scope, the host supports it and parallelism, context isolation or independence adds concrete value. A setting alone is not permission.

Give each temporary worker the necessary inputs, responsibility, allowed write area, expected evidence, budget and stop condition. Run only independent work with isolated writes in parallel; serialize shared surfaces and dependencies. Keep reviewers separate from authors. End assignments once their outputs arrive. Inspect the results, reconcile changes under one lead and verify the integrated version.
