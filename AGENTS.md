# Project Continuity & Git Sync Rules

This project is worked on across two machines (Office PC and Home Laptop) via GitHub.

## Session Start (Always Check Handoff)
- At the start of a new conversation or when the user asks to resume work, check if `HANDOFF.md` exists in the project root and read it before making changes.
- Also check `.chat-history/latest_chat.md` (if present) for the latest synced conversation history from the other PC.
- Keep responses aligned with the current state and next steps recorded in `HANDOFF.md`.

## Session End (Handoff Updates)
- When the user says "handoff update karo", "update handoff", "wrap up", or indicates they are finishing work on this PC, follow `.agents/skills/session-handoff/SKILL.md` to update `HANDOFF.md`.

## Security & Git Hygiene
- Never commit or stage secrets (`.env`, `Master Key.txt`, API keys, keystores, `.jks`) or large compiled artifacts (`*.apk`, `*.aab`, `*.zip`, `build/`, `dist/`, `node_modules/`).
- If adding new secret/config files, ensure they are covered in `.gitignore` and document only non-secret placeholders in `.env.example`.
