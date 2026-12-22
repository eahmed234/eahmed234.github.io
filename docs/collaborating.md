# Running the rewrite queue as a collaborator

How a second person runs the note rewrites on their own Mac, with GitHub Copilot CLI and a Claude model,
against the same repository. Nothing here needs Obsidian.

## The arrangement

- One queue, one set of ledgers, one branch (`drafts`). **Only one person runs the queue at a time** —
  agree it in person before starting. Two runs at once would edit the same ledgers and conflict.
- You commit to `drafts` and push `drafts`. **Never push to `main`**: pushing `main` publishes the site,
  and that is the owner's decision.
- Finished notes are listed in `docs/queue-done.txt`, which is in git: after you pull, the queue skips
  everything already done, whoever did it.
- Your commits carry your own name, so it is clear which notes your runs produced.

## One-time setup

1. **Access.** Accept the collaborator invitation to `eahmed234/obsidianbackup` on GitHub.
2. **Tools.** In Terminal:
   ```bash
   git --version        # installs the Xcode command-line tools if missing
   python3 --version    # 3.9 or later; comes with the same tools
   ```
   Install GitHub Copilot CLI by following GitHub's install instructions for Copilot CLI (at the time of
   writing, `npm install -g @github/copilot`), then run `copilot` once and sign in with your enterprise
   GitHub account. Your organisation must have the Copilot CLI policy enabled.
3. **Pick the model.** In `copilot`, type `/model` and note the exact name of the Claude Sonnet model on
   offer (for example `claude-sonnet-4.5`; newer ones will have other names). Use the newest Sonnet.
4. **Clone and check out `drafts`:**
   ```bash
   git clone https://github.com/eahmed234/obsidianbackup.git
   cd obsidianbackup
   git checkout drafts
   ```
5. **Your name on commits:**
   ```bash
   git config user.name  "Your Name"
   git config user.email "you@example.com"
   ```
6. **Check the tools work:** `python3 audit.py --no-content` should end with every check passing.

## First run: one short note

Do this once, with the owner, before any batch. It is the test that Copilot follows the procedures.

```bash
git pull
printf '%s\n' "Ghazwat Badr al-Mawʿid" > review/queue.txt     # or any short note from docs/rewrite-order.txt
AGENT=copilot MODEL=claude-sonnet-4.5 AUDIT_MODEL=claude-opus-4.5 ./rewrite-queue.sh
```

`AUDIT_MODEL` is the model of the blind audit (and of its fix, unless `FIX_MODEL` is set). It defaults
to `sonnet`, which is Claude Code's name, so with Copilot give the full name of the newest Opus that
`/model` lists; the script stops and says so if you leave it out.

Then read the new note, its ledger in `ledger/`, `review/<note>.verify.md`, and the blind audit's
`review/<note>.blind.md` and `review/<note>.fixes.md` together. If it looks right,
push (`git push origin drafts`).

## The routine

```bash
git pull                                                          # 1. take the latest drafts
AGENT=copilot MODEL=claude-sonnet-4.5 AUDIT_MODEL=claude-opus-4.5 LIMIT=10 \
  ./rewrite-queue.sh docs/rewrite-order.txt                       # 2. the next ten notes in order
git push origin drafts                                            # 3. hand them back
```

- `docs/rewrite-order.txt` is the full list, in order of exposure (notes linked from `Start Here.md` first,
  then the most-flagged, then people); finished notes are skipped, so it never needs editing.
- With Copilot the notes run one after the other (`JOBS=1`); `JOBS=3` works on three at once, each in its own
  checkout, if your Copilot plan allows it (`docs/handbook.md`, "Notes side by side, and the fix").
- `LIMIT=10` stops after ten notes. Leave it out to run until the list ends or something fails.
- Each note runs: ledger (only if its chapter has none; in parts for a long chapter, then the Bukhārī and
  Muslim reports it names) → rewrite → verify (in parts for a long note) → restyle (only if its prose is
  heavy) → blind audit → fix (only if
  the audit found something) → re-audit (only if it found a major error; its minor findings are fixed too) → checks, each in a fresh
  session, each committed by the script. The blind audit reads the note against the book pages without
  the ledgers, so it catches what the ledger got wrong.
- `BILLING` and `BUDGET` (the owner's spend cap for Claude Code: `docs/handbook.md`, "Billing and the spend
  cap") do not apply to Copilot; the script refuses them with `AGENT=copilot`.
- The full answer from each session is in `review/logs/`; the verifier's report is
  `review/<note>.verify.md`, the blind audit's `review/<note>.blind.md`, the fixer's `review/<note>.fixes.md`.
- A note whose major error survives the re-audit is **held**: it is listed in `docs/queue-held.txt` with
  the reason, left out of `docs/queue-done.txt`, and the run goes on. Tell the owner; do not delete the
  line yourself (deleting it makes the next run try the note again).
- Every audit adds a row to `docs/audit-log.tsv`; it is committed with the notes, so push it too.
- A point a session cannot settle is not left as a question: the note takes the cautious reading and the
  session adds a line to `docs/deferred.md`, committed with that step. You need not act on these; the
  owner looks for points that recur.

## When something stops

- **Ctrl-C, a closed lid, a usage limit:** run the same command again. The script sets the half-written
  note aside (`git stash`), and resumes at the step that was interrupted.
- **"✗ … failed":** read the log it names. Run again once the cause is fixed; tell the owner if unsure.
- **"Not on the drafts branch":** `git checkout drafts`.
- **A conflict on `git pull`:** stop and tell the owner rather than resolving a ledger or note by guesswork.

## What the agents must never do (the script and the skills already enforce these)

- Change the `unverified` / `verified` tag on any note. `verified` means a batch with the note passed the
  owner's spot-check (`spot_check.py`), and only he sets it.
- Add anything not found in the five source books.
- Answer, or add to, the questions in `ledger/QUESTIONS.md` — it holds only what the owner must rule on.
