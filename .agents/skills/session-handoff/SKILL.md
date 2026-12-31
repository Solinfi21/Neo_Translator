---
name: session-handoff
description: >-
  Use this skill when the user wants to save, update, or resume project context
  across PCs (for example: "handoff update karo", "update handoff", "save progress",
  "kaam resume karo", or starting work from HANDOFF.md on another machine).
---

# Session Handoff Skill

Maintain `HANDOFF.md` at the project root so Antigravity conversations stay continuous across Office PC and Home Laptop.

## When Resuming Work on a PC
1. Read `HANDOFF.md` in the project root.
2. Run `git status --short` and `git log -n 5 --oneline` to verify the working tree matches the last handoff.
3. Briefly confirm to the user what was done last and what the next step is before proceeding.

## When Updating Handoff Before Switching PCs
1. Run `git status --short` and `git diff --stat` (or `git log -n 3 --oneline` if already committed) to see exact changed files.
2. Update `HANDOFF.md` with:
   - **Last Updated**: Current date/time and PC name (Office or Home).
   - **Current Goal**: What feature/fix is actively in progress.
   - **Completed**: Concrete tasks finished in this session.
   - **Key Decisions / Notes**: Important technical choices, schema/env changes, or caveats.
   - **Active Files**: Key files touched or relevant right now.
   - **Next Steps**: Ordered, actionable steps to continue immediately on the other PC.
   - **Blockers / Open Questions**: Anything pending user input or broken.
3. Keep `HANDOFF.md` concise and factual — only record observed file paths, commands, and verified state.
4. Remind the user to run `sync-end.ps1` (or `git add`, `git commit`, `git push`) before shutting down the PC.
