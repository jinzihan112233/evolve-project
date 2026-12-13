# Match a capability to a fixed task

Before considering tools, lock the objective, inputs, outputs, required steps, permissions and acceptance criteria. Identify the specific gap and a direct way to proceed. If the direct path suffices, skip catalog searches.

## Decide whether to invoke

- Check the actual instructions and host availability, not just a name or installed file. Compare prerequisites, invocation rules, workflow, side effects, cost and output with the locked task.
- Give no priority to any author or installed bundle. Use Matt Pocock Skills sparingly, only for an exact, verified fit that works as-is and adds concrete value. Never force reuse. Skip partial, conflicting, unavailable or uncertain matches.
- Do not change requirements, add interviews, expand access or weaken proof to accommodate a tool. If it requires a user trigger, confirmation, delegation, commit or publication that is absent or out of scope, skip it. Never answer for the user.
- Use only the smallest useful capability. Avoid duplicate checks and recursive calls. Record only what happened: discovered, instructions inspected, invoked, result verified. Note missing permission or failure where it affects the outcome.

## Proceed without optional skills

| Need | Direct path |
| --- | --- |
| Specification or implementation | Describe one observable change, an invariant and dependencies; implement through existing interfaces. |
| Design or diagnosis | Compare the affected callers and testability, or isolate a minimal reproduction and turn it into a regression case. |
| Review | Check behavior against the specification and the change against project conventions. Self-review cannot satisfy required independence. |
| Specialized interaction | Exercise the real entry with available host tools. If the required observation is impossible, name the gap and leave it unverified. |

## Recommend without installing

Proactively recommend a highly suitable prerequisite skill even if it is not installed. Verify the candidate's public documentation and give the source, precise problem, evidence of fit, setup and operating costs, permissions and the no-install alternative. A recommendation is not evidence of availability. Never auto-install or make it mandatory. Installation needs separate user consent; continue feasible work without it.
