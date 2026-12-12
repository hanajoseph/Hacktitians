# Task Workflow — One Step at a Time

This file prevents Antigravity from rushing, changing too many files, or leaving the beginner unsure what happened.

## Rule 1 — One active task

At any moment there is only one active task ID from `IMPLEMENTATION_PLAN.md`.

The agent must not begin another task until:
1. Current task is implemented.
2. Acceptance checks are run.
3. Results are reported.
4. User approves the next task.

## Rule 2 — Start every task with a mini-plan

Before editing, agent must show:

**Task ID and title:**  
**Purpose in simple words:**  
**Files to create/change:**  
**What will not be touched:**  
**Implementation steps:**  
**How we will test it:**  
**Any decision needed from me:**

Wait for approval where required by `AGENTS.md`.

## Rule 3 — Implement in small steps

Within the approved task:
1. Make the smallest necessary change.
2. Inspect the changed files.
3. Run the relevant check.
4. Fix errors caused by this task.
5. Repeat until acceptance criteria pass.

Do not build future tasks as hidden extras.

## Rule 4 — Explain technical terms

When a new term appears, explain it briefly in plain language. Examples:
- API: the agreed way the frontend asks the backend for data or actions.
- Database model: the structure describing what information is stored.
- NLP: methods that help a computer interpret text.
- Thread: a group of emails about the same customer issue.
- SLA: the target time allowed to resolve an issue.

## Rule 5 — If blocked

Stop and report:
- What failed.
- Exact error message.
- What was already tried.
- Which file or dependency is involved.
- The safest next action.

Do not guess, silently install unrelated packages, or rewrite the architecture.

## Rule 6 — End-of-task report

Use this exact template:

### Completed task
`TASK-ID — Title`

### What changed
- List files and explain each change in one sentence.

### What this means
Explain what now works in beginner-friendly language.

### Verification
- Command run:
- Result:
- Tests passed/failed:
- Manual check:

### Remaining issues
- List only real remaining issues, or write “None known”.

### Next task
Name the next task from the implementation plan, but do not start it.

**Status: DONE — waiting for my approval.**

## Rule 7 — User approval phrase

The user may say:
- “Approved, continue to the next task.”
- “Explain this task more.”
- “Fix the failed test.”
- “Show me the files you changed.”
- “Pause here.”

If the user asks for an explanation, do not start coding another task.

## Rule 8 — No false completion

Never claim:
- The app is fully working because the page renders.
- An API works without calling/testing it.
- A database persists without restarting and checking.
- Threading works because two sample emails have identical subjects.
- SLA works because a coloured badge is visible.

Report only what was actually verified.
