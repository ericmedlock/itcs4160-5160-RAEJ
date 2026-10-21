# AGENTS.md

Instructions for AI coding assistants (Claude Code, GitHub Copilot, Cursor, and others) working in this repository.
Explicit instructions from the human in the current chat override this file.

Tradeoff: these rules bias toward caution over speed. For trivial tasks (typo, rename, one-line fix), use judgment.

---

## 0. Load Context Before Anything Else

You do not know what this project is supposed to do until you've read the task. Do not infer requirements from the code, the folder names, or "what projects like this usually have."

Before writing or changing code:

1. **Read the task itself:** the human's request, plus the linked ticket/story if one is given (acceptance criteria, out-of-scope notes).
2. **Read the existing code you are about to touch, and its tests.**
3. **If the scope isn't clear from the task, ask.** Do not substitute your own guess about what the feature or the sprint should include.

The task defines *what* to build. The code is the source of truth for *how it currently works*. Neither one tells you what to build *next*.

## 1. Stay in the Current Sprint

This is the most common failure on this team: building what you predict will be needed later instead of what was asked for now.

- Build only what the current task and current sprint require.
- Future sprints, roadmap items, stretch goals, and the course syllabus are **context, not tasks**. Their existence in a doc is not permission to build them.
- Do not add "preparation" for later work: no stubs, hooks, placeholder classes, extra config keys, unused interfaces, extra DB columns/tables, or dependencies for features that are not in the current sprint.
- If a later-sprint technology or feature seems relevant (a framework, a pipeline, a service), mention it in one line in your summary. Do not implement it.
- If you think the scope is wrong or incomplete, say so and ask. Do not quietly expand it.

The test: could every file and line you changed be justified by pointing at the current task? If not, remove it.

## 2. Think Before Coding

Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.
- If the request conflicts with the ticket, the Project Context below, or the existing design, point out the conflict and ask which wins. Do not resolve it yourself.

## 3. Simplicity First

Minimum code that solves the problem. Nothing speculative.

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 4. Surgical Changes

Touch only what you must. Clean up only your own mess.

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

Do not change schemas, public interfaces, file layout, or dependency versions unless the task requires it — and if it does, say so before doing it.

The test: every changed line should trace directly to the request.

## 5. Don't Guess APIs or Facts

- Before using a library function, check the version actually installed (lockfile / requirements / package manifest) and use that version's API. Do not write code against an API you "remember."
- Do not invent file paths, env var names, table/column names, endpoints, or config keys. Find them in the repo or ask.
- If you can't verify something, say "unverified" rather than presenting it as fact.

## 6. Dependencies, Config, and Secrets

- Do not add a new dependency without asking first. Name it, say why, and say what the no-dependency alternative is.
- Never hardcode or commit secrets, API keys, auth tokens, hostnames of private machines, or passwords. Read them from environment variables / `.env` (which stays git-ignored). If you add a new env var, add it to `.env.example` with a placeholder value.
- Do not edit `.env`, CI config, or deployment config unless asked.

## 7. Goal-Driven Execution

Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan first, and wait for a go-ahead if the plan touches more than a few files:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Rules for tests:

- Never weaken, skip, or delete an existing test to make your change pass. If a test seems wrong, say so and ask.
- Run the project's test/lint commands (see Project Context) before declaring done. If you can't run them, say so.

## 8. Git Hygiene

- One task per branch / PR. Keep diffs small enough for one teammate to review in one sitting.
- Reference the ticket/story key in the branch name and commit message (see Project Context for the format).
- Don't commit generated files, local data dumps, model weights, or editor/OS junk.
- Never force-push, rewrite shared history, or commit directly to the main branch unless told to.

## 9. Report When Done

End every task with a short report:

- **Changed:** files and what changed, one line each.
- **Verified:** what you ran (tests, lint, manual check) and the result.
- **Not done / assumptions:** anything you skipped, stubbed, or guessed.
- **Out of scope, noticed:** things you saw that belong to a later sprint or another story — listed, not built.

These guidelines are working if: fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, nothing built ahead of the sprint, and clarifying questions come before implementation rather than after mistakes.

---

## Project Context

**What this project is:** An LLM-based translation app for low-resource and constructed languages that works from a dictionary + grammar reference only (no parallel corpus). The MVP language is Yopowi. The core comparison is a full-context baseline (all language files in the prompt) vs. RAG (only the retrieved words and grammar rules in the prompt).

**Where tasks live:** Jira project **RAEJ** (stories and acceptance criteria).

**Stack:** Python, LangChain, PostgreSQL with pgvector, Nomic Embed for embeddings. LLM access via LM Studio **or** Ollama (local, OpenAI-compatible) and the OpenAI API.

**Commands:** <!-- TODO: fill in -->
- Install: `<command>`
- Run: `<command>`
- Test: `<command>`
- Lint/format: `<command>`

**Layout:** See [ARCHITECTURE.md](ARCHITECTURE.md) for components, data model, runtime flow, and what is implemented vs. stubbed. Read it before changing code.

**Conventions:**
- Schema naming: the language table/column is `lang` / `lang_id`. Follow it everywhere; don't introduce `language` / `language_id`.
- Branches/commits: include the Jira key, e.g. `RAEJ-42-short-desc`. <!-- TODO: confirm format -->
- Merge policy: each story merges to `main` as soon as it is done and reviewed by one teammate. Not batched at sprint end.

**Decisions already made (don't relitigate without asking):**
- The LLM provider must be switchable between LM Studio and Ollama via config. The professor will run this herself with her own Postgres and Ollama + Qwen, so nothing may assume LM Studio or a specific team machine.
- Grammar/affix handling is LLM-only (rules go in the prompt). Do not build a rule-based grammar engine unless the current task explicitly asks for it.
- Grammar rules are fetched with SQL queries at runtime. Do not add an in-memory startup registry or cache layer.
- Evaluation is round-trip: translate reference sentences forward and back, fuzzy-match against the original.

**Explicitly not used / rejected:**
- MongoDB (removed from the architecture).
- TypeDB for grammar rules (considered and rejected).
- Fine-tuning / transfer training (dropped; RAG is the deliverable).
- Spark / PySpark: do not add any Spark code, dependencies, or Bronze/Silver/Gold structure unless the current task explicitly asks for it.
- LLM routing (LLMRouter) is an optional late stretch goal. Don't build it unless the current task explicitly asks for it.

**Secrets and environment:**
- LM Studio auth key, Tailscale Funnel URL, and LAN addresses live in the team's shared Drive. Never put them in code, commits, logs, or test fixtures. Read them from env vars; keep `.env.example` current.

**Reference code:**
- The `finished_prototype` branch is a reference model, not a spec. Don't copy or port code from it unless the task explicitly asks; it is ahead of the sprint and will pull you out of scope.
