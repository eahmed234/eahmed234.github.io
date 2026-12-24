#!/usr/bin/env bash
# Rewrite, verify and blind-audit a list of notes with Claude Code (or GitHub Copilot CLI), one session
# per step, several notes side by side.
#
#   ./rewrite-queue.sh                 # reads review/queue.txt — one note name per line, # for comments
#   MODEL=opus ./rewrite-queue.sh big.txt
#   QUIET=1 ./rewrite-queue.sh         # one line per step instead of live progress
#   LIMIT=10 ./rewrite-queue.sh docs/rewrite-order.txt   # the next ten notes of the full list
#   JOBS=5 ./rewrite-queue.sh list.txt # notes worked on at the same time (default 3; 1 with AGENT=copilot)
#   JOBS=1 ./rewrite-queue.sh list.txt # one after the other in this folder, with live progress
#   FIX_RESUME=0 FIX_CHECK=0 ./rewrite-queue.sh list.txt   # always a fresh fix session / no check of the fix
#   AUDIT_MODEL=opus ./rewrite-queue.sh  # the blind audit and its fix on Opus (every step is on Sonnet by default)
#                                      # (per-step: LEDGER_MODEL REWRITE_MODEL VERIFY_MODEL RESTYLE_MODEL AUDIT_MODEL FIX_MODEL CHECK_MODEL)
#   RESTYLE=0 SAHIHAYN=0 ./rewrite-queue.sh list.txt   # leave out the readability pass / the Ṣaḥīḥayn pass
#   COVERAGE=0 ./rewrite-queue.sh list.txt   # a person's note: leave out the passes that read the chapters about them
#                                      # and look for what the note would lack (docs/coverage.md)
#   REDO=1 ./rewrite-queue.sh review/thin.txt   # take finished notes through every step again, with their
#                                      # ledgers kept (own done-list: docs/queue-done.redo.txt)
#   python3 audit.py --voice > review/restyle.txt && ONLY=restyle-note ./rewrite-queue.sh review/restyle.txt
#                                      # run one skill only (here: the wording pass) over a list
#   ONLY=audit-note ./rewrite-queue.sh docs/queue-done.txt
#                                      # bring notes finished before the blind audit existed up to standard:
#                                      # blind audit → fix → re-audit if there was a major finding
#   AGENT=copilot MODEL=<copilot model name> AUDIT_MODEL=<copilot model name> ./rewrite-queue.sh
#                                      # run the steps with Copilot CLI instead
#                                      # (see docs/collaborating.md; `copilot` then /model lists the names)
#   BUDGET=95 ./rewrite-queue.sh docs/rewrite-order.txt
#                                      # subscription login, capped: stop when this month's sessions have
#                                      # cost $95 at API rates (an estimate; it counts what the plan covers too)
#   BILLING=api BUDGET=95 ./rewrite-queue.sh docs/rewrite-order.txt
#                                      # bill the API key in ANTHROPIC_API_KEY instead of the subscription,
#                                      # and continue the rewrite in order until $95 is spent this month
#   BILLING=api BUDGET=95 ONLY=audit-note ./rewrite-queue.sh docs/queue-done.txt
#                                      # the same, to finish the audit backfill
#   ./rewrite-queue.sh --spend         # this month's spend by billing and by step, and exit
#
# Side by side (JOBS > 1). Each note is worked on in a checkout of its own (a git worktree under
# ~/.local/state/nabiwiki-queue, or QUEUE_WORK), on a branch queue/<id>, by this same script; when it is
# finished its commits are merged into drafts here, its reports are copied to review/, and the checkout is
# removed. queue_merge.py merges the files every note touches (done lists, audit log, deferred points,
# "feeds:" lines). Two notes that would both ledger the same source page never run together. If one note fails, no new note
# is started, the others finish, and the failed one keeps its checkout: the next run resumes it there. The
# sessions see only what is committed: uncommitted changes to the skills or tools do not reach them.
#
# The fix. The session that verified the note is resumed to fix it: it has the pages and ledgers in front of
# it, so it costs a fraction of a new one. Only while its prompt cache is warm (5 minutes with an API key, an
# hour on a subscription), and not for a note verified in parts; otherwise, or if the resumed fix fails,
# fix-note runs in a fresh session on FIX_MODEL. Then fix_check.py lists what changed, and a short session
# (check-fix) reads the changed paragraphs and repairs what the fix broke, before anything is committed.
#
# Money. Every Claude session adds a row to review/spend.tsv: time, note, step, model, who was billed
# (api | subscription, read from the session itself), cost in USD, outcome. The cost is Claude Code's own
# estimate at list prices, not an invoice: keep a margin, and set a spend limit in the Console (or the
# claude.ai usage settings) as the real backstop.
#   BILLING=api   bill ANTHROPIC_API_KEY (export it yourself; the script never prints or stores it). The run
#                 stops at once if a session turns out to have been billed to the subscription instead.
#                 Without BILLING the subscription login is used, and the run refuses to start while
#                 ANTHROPIC_API_KEY is set, so credits are never spent by accident.
#   BUDGET=<usd>  cap on this month's rows of the current billing mode. No note is started with less than
#                 NOTE_RESERVE (default 4) left; every step runs with --max-budget-usd = the smaller of
#                 STEP_CAP (default 5) and what is left; with less than STEP_MIN (0.50) left the run stops
#                 before the step and the next run resumes there. A capped step may overshoot slightly.
#                 With JOBS > 1 each note's steps may use only their share (1/JOBS) of what is left, so that
#                 notes running together cannot overspend; near the cap the run therefore stops a little early.
#
# The ledger of a long chapter is built one part per session (review/<note>.ledger-state.txt records the
# page reached), then one session ledgers the Bukhārī and Muslim reports the chapter's pages name
# (review/<note>.sahihayn.md). A person's note then gets two more sessions: one ledgers the chapters of Subul
# al-Hudā about the person (python3 audit.py --owed <note>), one goes down docs/coverage.md and ledgers what
# is still missing — campaigns, later life, death (review/<note>.coverage.md). A long note is verified in parts (python3 audit.py --packet <note> --parts),
# each with only the ledger entries its sections cite, so that all of it is read. After verify, a note whose
# prose is heavy (python3 audit.py --readability <note>) gets a wording pass (restyle-note) before the
# blind audit, which therefore reads the final text; the pass is discarded if it changed anything but prose.
#
# Each note: ledger (only if its own is missing) → rewrite → verify → blind audit (audit-note: reads the
# note against its pages without the ledgers) → fix (fix-note, only if the audit found anything) →
# re-audit (only if the first audit found a MAJOR error; its minor findings are fixed too, in a second
# fix session, with no third audit) → the mechanical checks of audit.py.
# A note that still has a major finding after the re-audit is not marked done: it is written to
# docs/queue-held.txt with the reason, and the run goes on with the next note. Held notes are skipped
# until their line is deleted from that file. Every blind audit adds a row to docs/audit-log.tsv.
# A point a session cannot settle is not a question for the owner: it takes the cautious reading and
# appends a line to docs/deferred.md, which is committed with that step.
#
# Safe to interrupt (Ctrl-C) at any point. On the next start it puts the interrupted note back to its last
# commit (the half-written edits go to `git stash`, not lost), clears a stale git lock, and resumes at the
# step that was interrupted — a rewrite, verify or fix that had already been committed is not done again.
# A fix whose check did not get to run (limit, network) is not set aside: it stays uncommitted and the next
# run resumes at the check.
#
# A commit takes only what its step was for: the note, the ledger files, link_names.json, site_search.json and
# docs/deferred.md as far as they changed since the step began, another note if the session's own log shows that it edited it
# (a hub line; not with AGENT=copilot, which leaves no such log), and the script's own lists. Anything else stays uncommitted
# (and is named if it changed during the step). A note with uncommitted edits is not started. Nothing is
# committed on a branch other than drafts or queue/*.
#
# Usage limit. A session that ends because the plan's limit is reached is waited for: until the reset time
# its stream gives, plus LIMIT_GRACE (90 s), then the step runs again, once. MAX_WAIT (default 5h10m; also
# e.g. 90m, or a number of minutes; 0: never wait) is the longest wait — a later reset, as the weekly limit's
# usually is, stops the run.
#
# Finished notes are recorded in docs/queue-done.txt, which is tracked in git, so a note finished on one
# machine is skipped on every other after a pull. Notes that have passed the blind audit, by either route,
# are also in docs/queue-done.audit-note.txt (the done-list of ONLY=audit-note). It stops at the first
# failure (a held note is not a failure).
# Commits carry your own git name and email (git config user.name / user.email), or COMMIT_NAME and
# COMMIT_EMAIL if set; only if neither is set does it reuse the last commit's author.
# Nothing is pushed: push drafts yourself when the batch is done (git push origin drafts).
set -u -o pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
WORKER="${QUEUE_WORKER:-}"             # set by a JOBS run for its own children: the checkout to work in
cd "${WORKER:-$(dirname "$0")}" || exit 1
SPEND="${QUEUE_SPEND:-review/spend.tsv}" # one row per Claude session: what it cost and who was billed
if [ "${1:-}" = --spend ]; then
  [ -s "$SPEND" ] || { echo "No sessions recorded yet (no $SPEND)."; exit 0; }
  echo "Sessions recorded in $(date +%Y-%m) (estimates at API list prices; $SPEND):"
  awk -F'\t' -v m="$(date +%Y-%m)" 'NR > 1 && substr($1, 1, 7) == m { c[$5] += $6; n[$5]++ }
    END { for (k in c) printf "  %-13s $%8.2f  %4d sessions\n", k, c[k], n[k] }' "$SPEND" | sort
  echo "By step:"
  awk -F'\t' -v m="$(date +%Y-%m)" 'NR > 1 && substr($1, 1, 7) == m { k = $5 "  " $3; c[k] += $6; n[k]++ }
    END { for (k in c) printf "  %-29s $%8.2f  %4d sessions, average $%.2f\n", k, c[k], n[k], c[k] / n[k] }' "$SPEND" | sort
  exit 0
fi
QUEUE="${1:-review/queue.txt}"
MODEL="${MODEL:-sonnet}"
REWRITE_MODEL="${REWRITE_MODEL:-$MODEL}"   # per-step models, e.g. REWRITE_MODEL=haiku VERIFY_MODEL=sonnet
VERIFY_MODEL="${VERIFY_MODEL:-$MODEL}"
LEDGER_MODEL="${LEDGER_MODEL:-$REWRITE_MODEL}"  # the note's own ledger, built first in a session of its own if missing
RESTYLE_MODEL="${RESTYLE_MODEL:-$REWRITE_MODEL}"  # the readability pass after verify (wording only)
RESTYLE="${RESTYLE:-1}"                # RESTYLE=0: no readability pass
SAHIHAYN="${SAHIHAYN:-1}"              # SAHIHAYN=0: no pass for the Bukhārī and Muslim reports
COVERAGE="${COVERAGE:-1}"              # COVERAGE=0: no chapters pass and no coverage pass for a person's note
COVERAGE_MIN="${COVERAGE_MIN:-5}"      # the coverage pass runs if at least this many chapters name the person
AUDIT_MODEL="${AUDIT_MODEL:-sonnet}"   # the blind audit: the reading that must catch what the others missed (Sonnet 5.6 matched Opus 5.6: docs/handbook.md)
FIX_MODEL="${FIX_MODEL:-$AUDIT_MODEL}" # applies the blind report, when the verifier's session cannot be resumed
CHECK_MODEL="${CHECK_MODEL:-$MODEL}"   # reads what the fix changed
FIX_RESUME="${FIX_RESUME:-1}"          # FIX_RESUME=0: every fix in a fresh session on FIX_MODEL
FIX_CHECK="${FIX_CHECK:-1}"            # FIX_CHECK=0: no check-fix session (fix_check.py still runs)
EFFORT="${EFFORT:-}"                   # EFFORT=medium ./rewrite-queue.sh — passed to claude --effort if set
AGENT="${AGENT:-claude}"               # claude | copilot
case "$AGENT" in
  claude) command -v claude > /dev/null || { echo "Claude Code (claude) is not installed — stopping."; exit 1; } ;;
  copilot)
    command -v copilot > /dev/null || { echo "GitHub Copilot CLI (copilot) is not installed — see docs/collaborating.md."; exit 1; }
    for m in "$LEDGER_MODEL" "$REWRITE_MODEL" "$VERIFY_MODEL" "$RESTYLE_MODEL" "$AUDIT_MODEL" "$FIX_MODEL" "$CHECK_MODEL"; do
      case "$m" in sonnet|opus|haiku) echo "With AGENT=copilot, give Copilot's full model names, e.g. MODEL=claude-sonnet-4.5, and AUDIT_MODEL too (it defaults to 'sonnet') — run copilot, then /model, to list them. Stopping."; exit 1 ;; esac
    done ;;
  *) echo "AGENT must be claude or copilot — stopping."; exit 1 ;;
esac
JOBS="${JOBS:-$([ "$AGENT" = copilot ] && echo 1 || echo 3)}"   # notes worked on at the same time
[[ $JOBS =~ ^[1-9][0-9]?$ ]] || { echo "JOBS must be a whole number from 1 to 99, not '$JOBS' — stopping."; exit 1; }
[ -z "$WORKER" ] || JOBS=1
SHARE="${QUEUE_SHARE:-1}"              # in a worker: how many notes may be spending at once
BILLING="${BILLING:-subscription}"     # subscription (the claude.ai login) | api (ANTHROPIC_API_KEY)
BUDGET="${BUDGET:-}"                   # BUDGET=95: cap in USD on this month's sessions of that billing mode
NOTE_RESERVE="${NOTE_RESERVE:-4}"      # with BUDGET: no note is started with less than this left
STEP_CAP="${STEP_CAP:-5}"              # with BUDGET: --max-budget-usd of one step (or what is left, if less)
STEP_MIN="${STEP_MIN:-0.50}"           # with BUDGET: with less than this left, stop before the step
case "$BILLING" in api|subscription) ;; *) echo "BILLING must be api or subscription — stopping."; exit 1 ;; esac
if [ "$AGENT" = copilot ]; then
  if [ "$BILLING" = api ] || [ -n "$BUDGET" ]; then echo "BILLING and BUDGET apply to Claude Code only, not to AGENT=copilot — stopping."; exit 1; fi
elif [ "$BILLING" = api ] && [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo "BILLING=api needs your API key in ANTHROPIC_API_KEY — fish: set -x ANTHROPIC_API_KEY <key>   bash: export ANTHROPIC_API_KEY=<key>"
  echo "Set it in your own shell: this script never prints, logs or stores the key. Stopping."; exit 1
elif [ "$BILLING" != api ] && [ -n "${ANTHROPIC_API_KEY:-}" ]; then
  echo "ANTHROPIC_API_KEY is set, so these sessions would be billed to your API credits, not the subscription."
  echo "Either run with BILLING=api, or unset the key (fish: set -e ANTHROPIC_API_KEY   bash: unset ANTHROPIC_API_KEY). Stopping."; exit 1
fi
if [ -n "$BUDGET" ]; then
  re='^([0-9]+\.?[0-9]*|\.[0-9]+)$'
  for m in "$BUDGET" "$NOTE_RESERVE" "$STEP_CAP" "$STEP_MIN"; do
    [[ $m =~ $re ]] && awk -v x="$m" 'BEGIN { exit !(x > 0) }' \
      || { echo "BUDGET, NOTE_RESERVE, STEP_CAP and STEP_MIN must be positive numbers (e.g. BUDGET=95 or 12.50), not '$m' — stopping."; exit 1; }
  done
fi
MAX_WAIT="${MAX_WAIT:-5h10m}"          # longest wait for a usage limit to reset; 0: stop instead
LIMIT_GRACE="${LIMIT_GRACE:-90}"       # seconds waited past the reset
LIMIT_BEAT="${LIMIT_BEAT:-600}"        # seconds between the "still waiting" lines
if [[ $MAX_WAIT =~ ^([0-9]+)h(([0-9]+)m)?$ ]]; then MAX_WAIT_S=$(( 10#${BASH_REMATCH[1]} * 3600 + 10#${BASH_REMATCH[3]:-0} * 60 ))
elif [[ $MAX_WAIT =~ ^([0-9]+)m?$ ]]; then MAX_WAIT_S=$(( 10#${BASH_REMATCH[1]} * 60 ))
else echo "MAX_WAIT must look like 5h10m, 90m or 0, not '$MAX_WAIT' — stopping."; exit 1; fi
QUIET="${QUIET:-}"
LOGS=review/logs
ONLY="${ONLY:-}"                       # run just this skill per note, with its own done-list
case "$ONLY" in fix-note) echo "fix-note needs a blind report: run ONLY=audit-note, which runs the fix after the audit — stopping."; exit 1 ;; esac
# The done-list is tracked in git (docs/), so every collaborator's machine knows what is finished.
DONE=docs/queue-done.txt; [ -z "$ONLY" ] || DONE="docs/queue-done.$ONLY.txt"
REDO="${REDO:-}"                       # REDO=1: take finished notes through every step again
if [ -n "$REDO" ]; then
  [ -z "$ONLY" ] || { echo "REDO=1 runs every step, so it does not go with ONLY=$ONLY — stopping."; exit 1; }
  DONE=docs/queue-done.redo.txt
fi
AUDITED=docs/queue-done.audit-note.txt # notes that passed the blind audit — written by full runs too
HELD=docs/queue-held.txt               # "<note> TAB <date> TAB <reason>": a major finding survived the re-audit
AUDITLOG=docs/audit-log.tsv            # one row per blind audit
DEFERRED=docs/deferred.md              # points a session could not settle: the cautious reading taken, one line each
STATE=review/in-progress.txt           # "<step> TAB <HEAD when the step began> TAB <note>" while a step runs
RESUME=review/resume.txt               # "<note> TAB <stage>": where recover() says an interrupted audit resumes
BASELINE=review/step-baseline.txt      # "<HEAD> TAB <note>", then the files already edited when the step began
STEPLOGS=review/step-logs.txt          # the event streams of the sessions the current step has run
mkdir -p "$LOGS" docs; touch "$DONE" review/rewritten.txt review/verified.txt
OLD_DONE=review/done.txt; [ -z "$REDO" ] || OLD_DONE=review/done.redo.txt; [ -z "$ONLY" ] || OLD_DONE="review/done.$ONLY.txt"
if [ -s "$OLD_DONE" ]; then             # carry over the old, untracked list once
  sort -u "$OLD_DONE" "$DONE" -o "$DONE.tmp" && mv "$DONE.tmp" "$DONE" && mv "$OLD_DONE" "$OLD_DONE.migrated"
  echo "Moved the finished-notes list into $DONE (tracked in git)."
fi

# Commit identity: COMMIT_NAME/COMMIT_EMAIL, else the user's own git config, else the last commit's author.
GIT_NAME="${COMMIT_NAME:-$(git config user.name || true)}"
GIT_EMAIL="${COMMIT_EMAIL:-$(git config user.email || true)}"
[ -n "$GIT_NAME" ] || GIT_NAME="$(git log -1 --format=%an)"
[ -n "$GIT_EMAIL" ] || GIT_EMAIL="$(git log -1 --format=%ae)"
gitc() { git -c user.name="$GIT_NAME" -c user.email="$GIT_EMAIL" "$@"; }
on_queue_branch() {   # before every commit and merge: the branch can be switched under a run that takes hours
  local b; b="$(git branch --show-current)"
  case "$b" in drafts|queue/*) ;; *) echo "  ✗ the checkout is now on '${b:-no branch}', not drafts — stopping; nothing is committed there."; exit 1 ;; esac
}

# ── What a step may commit or set aside. A file that was already edited when the step began is not the step's.
dirty_files() {   # every uncommitted file a commit of this script could concern, one per line
  git status --porcelain -z --no-renames --untracked-files=all -- ':(glob)*.md' ledger link_names.json site_search.json "$DEFERRED" \
    | tr '\0' '\n' | cut -c4-
}
take_baseline() {   # take_baseline <HEAD> <note> [<file that is the step's although it is edited>…]
  local head="$1" n="$2" f; shift 2
  { printf '%s\t%s\n' "$head" "$n"
    dirty_files | while IFS= read -r f; do
      [ $# -eq 0 ] || ! printf '%s\n' "$@" | grep -xF -- "$f" > /dev/null || continue
      printf '%s\n' "$f"
    done; } > "$BASELINE"
}
session_notes() {   # the other notes this step's sessions edited themselves (a hub line, a note the ledger settles)
  [ -s "$STEPLOGS" ] || return 0
  python3 - "$STEPLOGS" "$PWD" << 'PY'
import json, os, sys
seen = set()
for log in open(sys.argv[1], encoding="utf-8").read().split("\n"):
    for path in (log, log[:-len(".jsonl")] + ".limit.jsonl") if log.endswith(".jsonl") else ():
        try: fh = open(path, encoding="utf-8", errors="replace")
        except OSError: continue
        with fh:
            for line in fh:
                if '"tool_use"' not in line: continue
                try: ev = json.loads(line)
                except ValueError: continue
                content = (ev.get("message") or {}).get("content") if isinstance(ev, dict) else None
                for c in content if isinstance(content, list) else ():
                    if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in ("Edit", "Write"):
                        f = os.path.relpath(os.path.join(sys.argv[2], str((c.get("input") or {}).get("file_path") or ".")), sys.argv[2])
                        if f.endswith(".md") and "/" not in f and f not in ("CLAUDE.md", "GEMINI.md"): seen.add(f)
for f in sorted(seen): print(f)
PY
}
in_baseline() { [ -f "$BASELINE" ] && tail -n +2 "$BASELINE" | grep -xF -- "$1" > /dev/null; }
step_files() {   # step_files <note> — what has changed since the step began and belongs to it
  local f own
  own="$(session_notes)"
  dirty_files | while IFS= read -r f; do
    case "$f" in
      "$1.md"|ledger/*|link_names.json|site_search.json|"$DEFERRED") ;;
      *) grep -xF -- "$f" <<< "$own" > /dev/null || continue ;;
    esac
    in_baseline "$f" || printf '%s\n' "$f"
  done
}
set_aside() {   # set_aside <stash message> <file>… — stash these files only; nothing to do without files
  local msg="$1" f; shift
  local paths=()
  for f in "$@"; do   # an untracked deferred log stays where it is, so that stashing never removes the file
    [ "$f" != "$DEFERRED" ] || git ls-files --error-unmatch -- "$f" > /dev/null 2>&1 || continue
    paths+=("$f")
  done
  [ ${#paths[@]} -gt 0 ] || return 0
  git --literal-pathspecs stash push --include-untracked -m "$msg ($(date '+%F %H:%M'))" -- "${paths[@]}" > /dev/null
}
set_aside_step() {   # set_aside_step <note> <stash message> — the step's edits (link_names.json stays, as ever)
  local f files=()
  while IFS= read -r f; do [ -z "$f" ] || [ "$f" = link_names.json ] || files+=("$f"); done <<< "$(step_files "$1")"
  set_aside "$2" ${files[@]+"${files[@]}"}
}

# One run at a time on this machine (mkdir is atomic everywhere; flock does not exist on macOS).
LOCKDIR=review/.queue.lock.d
if ! mkdir "$LOCKDIR" 2> /dev/null; then
  if [ -f "$LOCKDIR/pid" ] && kill -0 "$(cat "$LOCKDIR/pid")" 2> /dev/null; then
    echo "Another rewrite-queue.sh run is active (pid $(cat "$LOCKDIR/pid")) — stopping."; exit 1
  fi
  echo "Clearing a lock left by a run that is no longer active."
  rm -rf "$LOCKDIR"; mkdir "$LOCKDIR" || { echo "Cannot take the run lock — stopping."; exit 1; }
fi
echo $$ > "$LOCKDIR/pid"
trap 'rm -rf "$LOCKDIR"' EXIT

if [ -n "$WORKER" ]; then
  case "$(git branch --show-current)" in queue/*) ;; *) echo "The checkout $WORKER is not on its queue/ branch — stopping."; exit 1 ;; esac
else [ "$(git branch --show-current)" = "drafts" ]; fi || { echo "Not on the drafts branch — stopping."; exit 1; }
[ -f "$QUEUE" ] || { echo "No queue file at $QUEUE"; exit 1; }

trim() {   # strip CR, surrounding spaces and a trailing .md
  local s="${1%$'\r'}"
  s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"
  printf '%s' "${s%.md}"
}
is_held() { [ -f "$HELD" ] && awk -F'\t' -v n="$1" '$1 == n { f = 1 } END { exit !f }' "$HELD"; }

# ── Money: review/spend.tsv, and the monthly cap (BUDGET). Sums are awk's: bash has no decimals.
spent() {   # this month's total for the current billing mode
  [ -f "$SPEND" ] || { echo 0.00; return 0; }
  awk -F'\t' -v m="$(date +%Y-%m)" -v b="$BILLING" 'NR > 1 && substr($1, 1, 7) == m && $5 == b { s += $6 } END { printf "%.2f", s }' "$SPEND"
}
left() { awk -v b="$BUDGET" -v s="$(spent)" 'BEGIN { printf "%.2f", b - s }'; }
share() { awk -v l="$(left)" -v n="$SHARE" 'BEGIN { printf "%.2f", l / n }'; }   # what one step may draw on
less() { awk -v a="$1" -v b="$2" 'BEGIN { exit !(a + 0 < b + 0) }'; }   # less <a> <b>
spent_line() {
  local who="API"; [ "$BILLING" = api ] || who="subscription, at API rates"
  if [ -n "$BUDGET" ]; then echo "spent \$$(spent) of \$$BUDGET this month ($who)"; else echo "spent \$$(spent) this month ($who; no BUDGET set)"; fi
}
record_spend() {   # record_spend <note> <step label> <model> <event stream> [<cost before>] — add the session's row; print "<billing> <subtype>"
  # A resumed session reports the cost of its whole life: <cost before> is what earlier rows already hold.
  [ -s "$SPEND" ] || printf 'timestamp\tnote\tstep\tmodel\tbilling\tcost_usd\toutcome\n' > "$SPEND"
  python3 - "$SPEND" "$(date '+%F %H:%M')" "$@" << 'PY'
import json, sys
spend, when, note, label, model, stream = sys.argv[1:7]
before = float(sys.argv[7]) if len(sys.argv) > 7 else 0.0
src = res = None
try:
    for line in open(stream, encoding="utf-8", errors="replace"):
        try: ev = json.loads(line)
        except ValueError: continue
        if not isinstance(ev, dict): continue
        if ev.get("type") == "system" and ev.get("subtype") == "init" and src is None: src = ev.get("apiKeySource") or "none"
        elif ev.get("type") == "result": res = ev
except OSError:
    pass
if src is None and res is None: sys.exit(0)          # the session never started: nothing was billed
billing = "subscription" if src in (None, "none") else "api"
sub, bad = "-", False
if res is not None:                                   # a row for every session that ended, failed ones too
    sub = "_".join(str(res.get("subtype") or "-").split())
    if res.get("is_error") and "budget" not in sub.lower() and "max budget" in str(res.get("result") or "").lower(): sub += "_budget"
    cost = res.get("total_cost_usd")
    cost = max(cost - before, 0) if isinstance(cost, (int, float)) else 0
    outcome = "ok" if sub == "success" and not res.get("is_error") else ("error" if sub == "success" else sub)
    with open(spend, "a", encoding="utf-8") as f:
        f.write("\t".join([when, note, label, model, billing, "{:.4f}".format(cost), outcome]) + "\n")
    bad = bool(res.get("is_error"))
print(billing, sub, "is_error" if bad else "-")
PY
}

# ── The session that may be resumed for the fix: review/<note>.session holds one line,
# "<session id> TAB <time it ended> TAB <model> TAB <cache lifetime, s> TAB <its cost so far>".
remember_session() {   # remember_session <note> <model> <event stream>
  python3 - "review/$1.session" "$2" "$3" << 'PY'
import json, os, sys, time
path, model, stream = sys.argv[1:4]
res, hour = None, False
for line in open(stream, encoding="utf-8", errors="replace"):
    try: ev = json.loads(line)
    except ValueError: continue
    if not isinstance(ev, dict): continue
    if ev.get("type") == "assistant":
        c = ((ev.get("message") or {}).get("usage") or {}).get("cache_creation") or {}
        hour = hour or bool(c.get("ephemeral_1h_input_tokens"))
    elif ev.get("type") == "result": res = ev
if res is None or res.get("is_error") or not res.get("session_id"):
    if os.path.exists(path): os.remove(path)
    sys.exit(0)
with open(path, "w", encoding="utf-8") as f:
    f.write("\t".join([res["session_id"], str(int(time.time())), model, "3600" if hour else "300",
                       "{:.6f}".format(res.get("total_cost_usd") or 0)]) + "\n")
PY
}
warm_session() {   # warm_session <note> — sets R_SID R_MODEL R_COST, or fails: nothing to resume, or its cache has gone cold
  local at ttl f="review/$1.session"
  R_SID=""; [ "$AGENT" = claude ] && [ "$FIX_RESUME" != 0 ] && [ -s "$f" ] || return 1
  IFS=$'\t' read -r R_SID at R_MODEL ttl R_COST < "$f" || return 1
  [[ $R_SID =~ ^[0-9a-fA-F-]{36}$ && $at =~ ^[0-9]+$ && $ttl =~ ^[0-9]+$ && $R_COST =~ ^[0-9.]+$ ]] || return 1
  [ $(( $(date +%s) - at )) -lt $(( ttl - 30 )) ]
}

# ── The plan's usage limit. Nothing is guessed: the stream must say the limit was hit (a status other than
# allowed / allowed_warning, or a failed result that says so) and give the reset time.
limit_reset() {   # limit_reset <event stream of a failed session> — print the reset time (epoch), or nothing
  python3 - "$1" << 'PY'
import json, re, sys
info, res, hit = None, None, []
def over(w): return str(w.get("status") or "allowed") not in ("allowed", "allowed_warning")
try:
    for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
        try: ev = json.loads(line)
        except ValueError: continue
        if not isinstance(ev, dict): continue
        if ev.get("type") == "result": res = ev
        elif ev.get("type") == "rate_limit_event":
            info = ev.get("rate_limit_info") or {}
            # the latest event stands: an earlier refusal that was followed by "allowed" is over
            hit = [w.get("resetsAt") for w in [info] + list((info.get("unifiedWindows") or {}).values()) if over(w)]
except OSError:
    sys.exit(0)
if not hit and res is not None and info is not None and res.get("is_error"):
    text = str(res.get("result") or "").lower()
    if re.search(r"(hit|reached) your [a-z0-9 -]{0,20}limit|usage limit reached", text):
        week = (info.get("unifiedWindows") or {}).get("seven_day") or {}
        hit = [week.get("resetsAt") if "week" in text else info.get("resetsAt")]
hit = [int(t) for t in hit if isinstance(t, (int, float))]
if hit: print(max(hit))
PY
}
clock_at() { date -d "@$1" '+%a %H:%M' 2> /dev/null || date -r "$1" '+%a %H:%M'; }
wait_until() {   # wait_until <epoch> — sleeps, with a line every LIMIT_BEAT seconds
  local rest
  while rest=$(( $1 - $(date +%s) )); [ "$rest" -gt 0 ]; do
    if [ "$rest" -gt "$LIMIT_BEAT" ]; then
      sleep "$LIMIT_BEAT"; echo "    still waiting for the usage limit: $(( ($1 - $(date +%s) + 59) / 60 )) min left"
    else sleep "$rest"; fi
  done
}
undo_attempt() {   # undo_attempt <skill> <note> <label> <copies> — put things as they were before the failed session
  local f files=()
  if [ -d "$4" ]; then   # what was already edited (the fix, before its check) goes back to how it stood
    while IFS= read -r f; do [ -z "$f" ] || cp -p "$4/$f" "$f" || return 1; done <<< "$(cd "$4" && find . -type f | sed 's|^\./||')"
  fi
  while IFS= read -r f; do [ -z "$f" ] || [ -f "$4/$f" ] || files+=("$f"); done <<< "$(step_files "$2")"
  set_aside "cut off by the usage limit, $3: $2" ${files[@]+"${files[@]}"} || return 1
  case "$1" in   # a half-written report must not pass for the next attempt's
    verify-note) case "$3" in verify-note-*) rm -f "review/$2.verify.${3#verify-note-}.md" ;; *) rm -f "review/$2.verify.md" ;; esac ;;
    audit-note) rm -f "review/$2.blind.md" ;;
    fix-note) rm -f "review/$2.fixes.md" ;;
    check-fix) rm -f "review/$2.check.md" ;;
    ledger) rm -f "review/$2.ledger-next.txt"; [ "$3" != ledger-coverage ] || rm -f "review/$2.coverage.md" ;;
  esac
}

# Live progress: turn Claude Code's event stream into one short line per action.
progress() {   # progress [<what a resumed session had cost before>]
  python3 -u -c '
import json, sys, time
before = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
t0 = time.time()
def clock(): return time.strftime("%M:%S", time.gmtime(time.time() - t0))
def short(s, n=110):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + "…"
final = ""
for line in sys.stdin:
    try:
        ev = json.loads(line)
    except ValueError:
        if line.strip(): print("      " + short(line), flush=True)
        continue
    kind = ev.get("type")
    if kind == "assistant":
        for block in ev.get("message", {}).get("content", []):
            if block.get("type") == "tool_use":
                i, name = block.get("input", {}), block.get("name", "?")
                what = i.get("command") or i.get("file_path") or i.get("pattern") or i.get("skill") or ""
                print(f"      {clock()}  {name:<5} {short(what)}", flush=True)
            elif block.get("type") == "text" and block.get("text", "").strip():
                final = block["text"].strip()
    elif kind == "result":
        final = (ev.get("result") or final).strip()
        cost = ev.get("total_cost_usd")
        turns = ev.get("num_turns", "?")
        money = ", ${:.2f} at API rates".format(max(cost - before, 0)) if isinstance(cost, (int, float)) else ""
        print("      {}  finished: {} turns{}{}".format(clock(), turns, money, " — ERROR" if ev.get("is_error") else ""), flush=True)
        if ev.get("is_error"):
            print("      " + short(final, 400), flush=True)
print("\n" + final + "\n")
' "$@"
}

# Every turn re-sends the whole session, so the fixed part matters: with only these four tools and no
# skills listing or MCP servers, a session starts at ~9k tokens instead of ~35k (measured Nov 2026).
# The skills still apply — the prompt names the SKILL.md file and the session reads it.
CLAUDE_FLAGS=(--permission-mode acceptEdits --strict-mcp-config
              --tools "Bash,Read,Write,Edit" --disable-slash-commands)
[ -z "$EFFORT" ] || CLAUDE_FLAGS+=(--effort "$EFFORT")
# The blind audit must not see the first reading. The skill and the prompt say so; these Read denials
# back them up (they do not stop a shell `cat`, so the skill remains the rule).
BLIND_FLAGS=(--disallowedTools "Read(./ledger/**)" "Read(./review/*.packet.md)" "Read(./review/*.verify.md)"
             "Read(./review/*.audit.txt)" "Read(./review/*.sheet.md)" "Read(./review/*.fixes.md)"
             "Read(./review/*.blind.1.md)" "Read(./review/logs/**)" "Read(./docs/deferred.md)"
             "Read(./review/*.verify.*.md)" "Read(./review/*.fixes.1.md)" "Read(./review/*.sahihayn.md)"
             "Read(./review/*.coverage.md)"
             "Read(./review/*.fixcheck.md)" "Read(./review/*.check.md)")
PACKET_ARGS=()   # set by a caller for one step: extra arguments for audit.py --packet (--part K/N, --lean)
STEP_EXTRA=""    # set by a caller for one step: a sentence added to the prompt
RESUME_SID=""    # set by a caller for one step: the session to resume (with R_MODEL and R_COST)

step() {   # step <skill> <note> [<log label>] — one session; after a usage limit, a wait and one more
  local RETRY_AT="" waited="" copies=review/retry f rc
  rm -rf "$copies"
  while IFS= read -r f; do   # what is already edited now, to restore it if the session has to be repeated
    [ -n "$f" ] && [ -f "$f" ] || continue
    mkdir -p "$copies/$(dirname "$f")" && cp -p "$f" "$copies/$f"
  done <<< "$(step_files "$2")"
  run_session "$@"; rc=$?
  if [ -n "$RETRY_AT" ]; then
    echo "    usage limit reached — waiting until $(clock_at "$RETRY_AT"), then running this step again"
    wait_until "$RETRY_AT"
    if undo_attempt "$1" "$2" "${3:-$1}" "$copies"; then RETRY_AT=""; run_session "$@"; rc=$?
    else echo "    could not put things back as they were before the step — not running it again"; rc=1; fi
  fi
  rm -rf "$copies"
  return "$rc"
}
run_session() {   # run_session <skill> <note> [<log label>] — sets RETRY_AT if the step is to be run again
  local log="$LOGS/$2.${3:-$1}.log" prompt="Follow .claude/skills/$1/SKILL.md for the note: $2" model="$MODEL"
  local extra=() cap=() rem rc seen prior=0
  if [ -n "$BUDGET" ]; then
    rem=$(share)
    if less "$rem" "$STEP_MIN"; then   # the state file stays, so the next run resumes at this step
      echo "    budget reached: $(spent_line) — stopping before this step. Run the same command again with more budget to resume here."
      exit 0
    fi
    cap=(--max-budget-usd "$(awk -v r="$rem" -v c="$STEP_CAP" 'BEGIN { printf "%.2f", (r < c) ? r : c }')")
  fi
  case "$1" in
    ledger) model="$LEDGER_MODEL" ;; rewrite-note) model="$REWRITE_MODEL" ;; verify-note) model="$VERIFY_MODEL" ;;
    audit-note) model="$AUDIT_MODEL" ;; fix-note) model="$FIX_MODEL" ;; restyle-note) model="$RESTYLE_MODEL" ;;
    check-fix) model="$CHECK_MODEL" ;;
  esac
  if [ -n "$RESUME_SID" ]; then
    model="$R_MODEL"; prior="$R_COST"; extra=(--resume "$RESUME_SID")
    # Its reported total includes what it cost before (record_spend takes that off); --max-budget-usd counts only the new part.
  fi
  if [ "$1" = audit-note ]; then
    # No packet: it holds the ledgers, and the blind audit is the reading that must not see them.
    rm -f "review/$2.packet.md"
    prompt="$prompt — BLIND: read only the note and the pages its footnotes cite. Do not open ledger/, docs/deferred.md, review/$2.packet.md, or any other file in review/ about this note (verify report, earlier blind report, fixes, logs), and do not run audit.py --packet, --sheet or --note. docs/coverage.md and audit.py --chapters, --where and --headings are open to you, for section 2b of the skill. Write your report to review/$2.blind.md; its first line must be the TALLY line."
    [ "$AGENT" = copilot ] || extra=("${BLIND_FLAGS[@]}")
  elif [ -n "$RESUME_SID" ]; then
    prompt="$prompt — you worked on this note earlier in this conversation, so its ledgers, the glossary and the questions file are already in front of you: do not open the packet or the ledgers again unless you need an entry you have not seen. The NOTE has changed since you last read it: read $2.md afresh before anything else. A second reader has now audited it blind. Do not defend what you passed before: where the page bears the finding out, apply it. Leave every paragraph you edit a whole: read it once from start to end, its footnotes included, before you finish."
  elif [ "$1" = check-fix ]; then
    prompt="$prompt — read review/$2.fixcheck.md, review/$2.blind.md and review/$2.fixes.md. Write review/$2.check.md; its first line must be the CHECK line."
  # Build the packet now, so the session starts by reading one file instead of searching for things.
  elif python3 audit.py --packet "$2" ${PACKET_ARGS[@]+"${PACKET_ARGS[@]}"} > /dev/null 2>&1; then
    prompt="$prompt — its packet is already at review/$2.packet.md (read it; no need to regenerate it first)."
  elif [ ${#PACKET_ARGS[@]} -gt 0 ]; then
    echo "    could not write the packet (audit.py --packet ${PACKET_ARGS[*]})"; return 1
  fi
  [ -z "$STEP_EXTRA" ] || prompt="$prompt $STEP_EXTRA"
  # The verifier gets the audit's findings ready-made, so it need not run the audit before starting.
  if [ "$1" = verify-note ]; then
    { echo "# audit.py --note"; python3 audit.py --note "$2" 2>&1
      echo; echo "# audit.py --ledger"; python3 audit.py --ledger 2>&1 | tail -15; } > "review/$2.audit.txt"
    prompt="$prompt The audit's current findings are in review/$2.audit.txt (read it instead of running the audit first)."
  fi
  if [ "$1" = fix-note ]; then
    prompt="$prompt The blind audit's report is review/$2.blind.md. Write review/$2.fixes.md; its first line must be the FIXES line."
  fi
  prompt="$prompt QUEUE MODE: this script is on the drafts branch and commits your files after you finish — do not run git at all (no status, diff, log, add or commit)."
  # No session here has ever been allowed to run a helper script (python3 <file>, python3 - <<EOF, python3 -c,
  # sed -i): each is refused, and a session that planned its edits as a script ends with nothing applied.
  prompt="$prompt The only shell command you can count on is python3 audit.py …: a helper script (python3 <file>, python3 - <<EOF, python3 -c) or sed -i is refused here, whatever the skill says about 'one short Python script'. Apply your changes with the Write tool (the whole file, once) or Edit, and write no file outside this folder — scratch files go in review/."
  if [ "$AGENT" = copilot ]; then
    # Copilot CLI: no event stream to show, so report the start and the end, and keep its answer in the log.
    local t0; t0=$(date +%s)
    echo "      running with Copilot ($model)…"
    copilot -p "$prompt" --model "$model" --allow-all-tools --deny-tool 'shell(git)' -s < /dev/null > "$log" 2>&1
    local rc=$?
    echo "      $(( ($(date +%s) - t0) / 60 )) min, exit $rc — answer in $log"
    [ "$rc" -eq 0 ] && tail -n 12 "$log" | sed 's/^/        /'
    return "$rc"
  fi
  # The event stream is kept in every mode (it carries the cost and who was billed); QUIET only hides it.
  grep -xF -- "$log.jsonl" "$STEPLOGS" > /dev/null 2>&1 || printf '%s\n' "$log.jsonl" >> "$STEPLOGS"
  claude -p "$prompt" --model "$model" "${CLAUDE_FLAGS[@]}" ${extra[@]+"${extra[@]}"} ${cap[@]+"${cap[@]}"} \
      --output-format stream-json --verbose < /dev/null 2> "$log.err" \
    | tee "$log.jsonl" | progress "$prior" | tee "$log" | if [ -n "$QUIET" ]; then cat > /dev/null; else grep -E '^      '; fi
  rc="${PIPESTATUS[0]}"
  stray_writes "$log"
  seen="$(record_spend "$2" "${3:-$1}" "$model" "$log.jsonl" "$prior")"
  case "${3:-$1}" in verify-note|fix-note|fix-note-2) remember_session "$2" "$model" "$log.jsonl" ;; esac
  case "$seen" in *[Bb]udget*)
    echo "    this step was stopped by its spending cap (--max-budget-usd ${cap[1]:-}) — it counts as a failed step."
    [ "$rc" -ne 0 ] || rc=1 ;;
  esac
  case "$BILLING $seen" in
    "api subscription "*) echo "  ✗ this session was billed to the subscription, not the API key — stopping. (Recorded in $SPEND.)"; exit 1 ;;
    "subscription api "*) echo "  ✗ this session was billed to an API key, not the subscription — stopping. (Recorded in $SPEND.)"; exit 1 ;;
  esac
  case "$seen" in *" is_error") [ "$rc" -ne 0 ] || rc=1 ;; esac
  if [ "$rc" -ne 0 ] && [ "$MAX_WAIT_S" -gt 0 ] && [ -z "${waited:-}" ]; then
    local reset; reset="$(limit_reset "$log.jsonl")"
    if [ -n "$reset" ]; then
      reset=$(( reset + LIMIT_GRACE ))
      if [ $(( reset - $(date +%s) )) -gt "$MAX_WAIT_S" ]; then
        echo "    usage limit reached; it resets $(clock_at "$reset"), further off than MAX_WAIT=$MAX_WAIT — not waiting."
      else
        RETRY_AT="$reset"; waited=1
        if [ -n "$RESUME_SID" ]; then   # the session's reported cost now includes the failed attempt
          R_COST="$(python3 -c 'import json,sys
c = float(sys.argv[2])
for l in open(sys.argv[1], encoding="utf-8", errors="replace"):
    try: e = json.loads(l)
    except ValueError: continue
    if isinstance(e, dict) and e.get("type") == "result": c = max(c, e.get("total_cost_usd") or 0)
print(c)' "$log.jsonl" "$R_COST")"
        fi
        mv -f "$log.jsonl" "$log.limit.jsonl"
      fi
    fi
  fi
  return "$rc"
}

# stray_writes <log> — a session's files belong in the vault; name any it wrote elsewhere, so they are not left lying about
stray_writes() {
  local out
  out="$(grep -a -E '^ +[0-9:]+ +(Write|Edit) +/' "$1" 2> /dev/null | sed -E 's/^ +[0-9:]+ +(Write|Edit) +//' | grep -v -F -- "$PWD/" | sort -u || true)"
  [ -z "$out" ] || { echo "    ! this session wrote outside the vault — delete what is not wanted:"; printf '%s\n' "$out" | sed 's/^/        /'; }
}

LIMIT="${LIMIT:-0}"     # LIMIT=10 ./rewrite-queue.sh list.txt  → stop after ten notes

commit_step() {   # commit_step <note> <what> [<extra path>…] — commit what the session changed: notes in the root, ledgers
  on_queue_branch
  # Sessions leave names unlinked; link_notes.py links the first mention of each, free of charge. It runs after
  # the rewrite, so the verify reads the links, and after every later step, always behind that step's guard.
  if [ "$2" != ledger ]; then python3 link_notes.py "$1" | head -n 1 | sed 's/^/    /' || echo "    ! link_notes.py failed — run it by hand: python3 link_notes.py \"$1\""; fi
  local f own paths=() others=() earlier=()
  own="$(session_notes)"
  while IFS= read -r f; do [ -z "$f" ] || paths+=("$f"); done <<< "$(step_files "$1")"
  for f in "${@:3}"; do [ -z "$(git status --porcelain -- "$f")" ] || paths+=("$f"); done   # the script's own lists
  while IFS= read -r f; do
    case "$f" in
      ""|"$1.md") ;;
      ledger/*|link_names.json|site_search.json|"$DEFERRED") ! in_baseline "$f" || earlier+=("$f") ;;
      *) if ! in_baseline "$f"; then grep -xF -- "$f" <<< "$own" > /dev/null || others+=("$f")
         elif grep -xF -- "$f" <<< "$own" > /dev/null; then earlier+=("$f"); fi ;;
    esac
  done <<< "$(dirty_files)"
  [ ${#others[@]} -eq 0 ] || echo "    ! left uncommitted (changed during the step, but not by its session): $(printf '%s; ' "${others[@]}")"
  [ ${#earlier[@]} -eq 0 ] || echo "    ! left uncommitted (edited before the step began): $(printf '%s; ' "${earlier[@]}")"
  if [ ${#paths[@]} -eq 0 ]; then echo "    ($2 changed nothing)"; return 0; fi
  git --literal-pathspecs add -A -- "${paths[@]}" || return 1
  if git --literal-pathspecs diff --cached --quiet -- "${paths[@]}"; then echo "    ($2 changed nothing)"; return 0; fi
  echo "    changed: $(git --literal-pathspecs -c core.quotepath=false diff --cached --name-only -- "${paths[@]}" | sed 's/\.md$//' | paste -sd ',' - | sed 's/,/, /g')"
  # The paths again: whatever else is staged here stays staged, and out of this commit.
  gitc --literal-pathspecs commit -q -m "vault backup: $2 $1" -- "${paths[@]}" || return 1
}

# ── The blind audit's reports. A missing or malformed first line is a failed step, never a clean result.
num() { printf '%d' "$((10#$1))"; }
read_tally() {   # read_tally <report> — sets T_CLAIMS T_MAJOR T_MINOR, or says what is wrong and fails
  local f="$1" first="" re='^TALLY claims=([0-9]+) major=([0-9]+) minor=([0-9]+)[[:space:]]*$' hm hn
  [ -s "$f" ] || { echo "    no report at $f"; return 1; }
  IFS= read -r first < "$f" || [ -n "$first" ] || true
  first="${first%$'\r'}"; first="${first#$'\xef\xbb\xbf'}"
  [[ $first =~ $re ]] || { echo "    the first line of $f is not 'TALLY claims=<n> major=<n> minor=<n>': $first"; return 1; }
  T_CLAIMS=$(num "${BASH_REMATCH[1]}"); T_MAJOR=$(num "${BASH_REMATCH[2]}"); T_MINOR=$(num "${BASH_REMATCH[3]}")
  [ "$T_CLAIMS" -gt 0 ] || { echo "    $f says claims=0: nothing was checked"; return 1; }
  grep -q '^PAGES READ:' "$f" || { echo "    $f has no 'PAGES READ:' line"; return 1; }
  hm=$(grep -cE '^### [0-9]+\. .*MAJOR' "$f"); hn=$(grep -cE '^### [0-9]+\. .*MINOR' "$f")
  [ "$hm" -eq "$T_MAJOR" ] && [ "$hn" -eq "$T_MINOR" ] \
    || { echo "    $f: the tally says $T_MAJOR major, $T_MINOR minor, but the findings list $hm major, $hn minor"; return 1; }
}
read_fixes() {   # read_fixes <fixes report> — sets F_APPLIED F_REJECTED F_DEFERRED, or fails
  local f="$1" first="" re='^FIXES applied=([0-9]+) rejected=([0-9]+) deferred=([0-9]+)[[:space:]]*$' lines
  [ -s "$f" ] || { echo "    no report at $f"; return 1; }
  IFS= read -r first < "$f" || [ -n "$first" ] || true
  first="${first%$'\r'}"; first="${first#$'\xef\xbb\xbf'}"
  [[ $first =~ $re ]] || { echo "    the first line of $f is not 'FIXES applied=<n> rejected=<n> deferred=<n>': $first"; return 1; }
  F_APPLIED=$(num "${BASH_REMATCH[1]}"); F_REJECTED=$(num "${BASH_REMATCH[2]}"); F_DEFERRED=$(num "${BASH_REMATCH[3]}")
  lines=$(grep -cE '^[0-9]+\. (APPLIED|REJECTED|DEFERRED)' "$f")
  [ "$lines" -eq $((F_APPLIED + F_REJECTED + F_DEFERRED)) ] \
    || echo "    (note: $f counts $((F_APPLIED + F_REJECTED + F_DEFERRED)) findings in its first line but has $lines finding lines)"
}
log_row() {   # log_row <note> <pass> <claims> <major> <minor> <applied> <rejected> <deferred> <outcome>
  [ -s "$AUDITLOG" ] || printf 'date\tnote\tpass\tclaims\tmajor\tminor\tapplied\trejected\tdeferred\toutcome\n' > "$AUDITLOG"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %H:%M')" "$@" >> "$AUDITLOG"
}
guard_fix() {   # guard_fix <note> — what the fix may and may not change in the frontmatter and links
  # Allowed: removing an alias, and removing or correcting a Hijrī year tag (<n>-ah), since rules B and C in
  # CLAUDE.md make those sourcing fixes. Refused: a new alias, any change to unverified/verified (the
  # owner's), any other tag, the title, or a new link target — these move the note in the hub, search
  # and link graph, which a sentence-level fix cannot see.
  python3 - "$1.md" << 'PY'
import re, subprocess, sys
path = sys.argv[1]
old = subprocess.run(["git", "show", "HEAD:" + path], capture_output=True, text=True).stdout
new = open(path, encoding="utf-8").read()
def values(text, key):   # a frontmatter key's values: scalar, inline [a, b] or block list
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    out, on = [], False
    for l in (m.group(1).split("\n") if m else []):
        k = re.match(re.escape(key) + r"\s*:(.*)$", l)
        if k:
            on, rest = True, k.group(1).strip()
            if rest.startswith("[") and rest.endswith("]"): out += rest[1:-1].split(",")
            elif rest: out.append(rest)
            continue
        item = re.match(r"\s*-\s*(.*)$", l)
        if on and item: out.append(item.group(1)); continue
        if on and not l.strip(): continue
        on = False
    return [v.strip().strip("'\"").strip() for v in out if v.strip()]
h1 = lambda t: next((l for l in t.split("\n") if l.startswith("# ")), "")
target = lambda inner: inner.split("|")[0].split("#")[0].rstrip("\\").strip()
links = lambda t: {target(x) for x in re.findall(r"\[\[([^\]\n]+)\]\]", t)} - {""}
year = lambda t: re.fullmatch(r"\d+-ah", t) is not None
bad = []
# A link the fix added is not worth the whole fix: it is unwrapped to the words the reader saw
# (link_notes.py adds the links that belong there when the step is committed).
added = links(new) - links(old)
def unwrap(m):
    if target(m.group(1)) not in added: return m.group(0)
    return m.group(1).split("|", 1)[-1]
if added: new = re.sub(r"\[\[([^\]\n]+)\]\]", unwrap, new)
if values(old, "title") != values(new, "title"): bad.append("title")
if h1(old) != h1(new): bad.append("the # title line")
added_alias = set(values(new, "aliases")) - set(values(old, "aliases"))
if added_alias: bad.append("aliases added: " + ", ".join(sorted(added_alias)))
t_old, t_new = set(values(old, "tags")), set(values(new, "tags"))
gone, came = t_old - t_new, t_new - t_old
ver = (gone | came) & {"unverified", "verified"}
if ver: bad.append("verification tag changed: " + ", ".join(sorted(ver)))
other = {t for t in gone | came if not year(t)} - ver
if other: bad.append("tags changed: " + ", ".join(sorted(other)))
y_gone, y_came = {t for t in gone if year(t)}, {t for t in came if year(t)}
if y_came and len(y_came) > len(y_gone): bad.append("year tag added: " + ", ".join(sorted(y_came)))
if bad:
    print("    the fix changed what it must defer: " + "; ".join(bad)); sys.exit(1)
if added:
    with open(path, encoding="utf-8", newline="") as fh: raw = fh.read()
    with open(path, "w", encoding="utf-8", newline="") as fh: fh.write(re.sub(r"\[\[([^\]\n]+)\]\]", unwrap, raw))
    print("    unwrapped the link(s) the fix added: " + ", ".join(sorted(added)))
PY
}
check_fix() {   # check_fix <note> <fix label> — read what the fix changed; repair a broken sentence
  local n="$1" rp="review/$1.check.md" seen rc before first="" re='^CHECK problems=([0-9]+) repaired=([0-9]+)[[:space:]]*$'
  seen="$(python3 fix_check.py "$n" --out "review/$n.fixcheck.md")"; rc=$?
  case "$seen" in CHANGED\ *) ;; *) echo "    fix_check.py failed on $n.md"; return 1 ;; esac
  case "$seen" in "CHANGED 0 "*) echo "    check of the fix: the note was not changed"; return 0 ;; esac
  if [ "$FIX_CHECK" != 0 ]; then
    echo "    checking what the fix changed ($(head -n 1 <<< "$seen" | tr 'A-Z' 'a-z'))"
    rm -f "$rp"; before="$(git diff HEAD -- ledger "$DEFERRED" | git hash-object --stdin)"
    # From here until the check has reported, an interrupted run keeps the fix and resumes at the check.
    # review/<note>.checkfix: "<fix label> TAB <was it a resumed fix> TAB <the note's hash, once the check has
    # failed to run>", then the files the fix changed.
    { printf '%s\t%s\t-\n' "$2" "$FIX_WAS_RESUMED"; step_files "$n"; } > "review/$n.checkfix"
    set_state check-fix "$n"
    step check-fix "$n" "$2.check"; rc=$?
    [ "$(git diff HEAD -- ledger "$DEFERRED" | git hash-object --stdin)" = "$before" ] || { echo "    the check of the fix changed a ledger or $DEFERRED, which it must not do"; set_state "$2" "$n"; return 1; }
    [ "$rc" -eq 0 ] || { echo "    the check of the fix did not run — see $LOGS/$n.$2.check.log"; check_not_run "$n"; return 3; }
    [ ! -s "$rp" ] || IFS= read -r first < "$rp" || [ -n "$first" ] || true
    [[ ${first%$'\r'} =~ $re ]] || { echo "    the first line of $rp is not 'CHECK problems=<n> repaired=<n>': $first"; check_not_run "$n"; return 3; }
    set_state "$2" "$n"; rm -f "review/$n.checkfix"
    echo "    check of the fix: ${BASH_REMATCH[1]} problem(s), ${BASH_REMATCH[2]} repaired"
    if [ "$(num "${BASH_REMATCH[2]}")" -lt "$(num "${BASH_REMATCH[1]}")" ]; then grep -E '^[0-9]+\. LEFT' "$rp" | sed 's/^/      - /'; return 1; fi
    seen="$(python3 fix_check.py "$n")"; rc=$?
  fi
  [ "$rc" -eq 0 ] || { echo "    the fix left broken footnotes:"; printf '%s\n' "$seen" | sed '1d; s/^/    /'; return 1; }
}
check_not_run() {   # check_not_run <note> — remember the note as the run leaves it, to see later edits
  awk -F'\t' -v OFS='\t' -v h="$(git hash-object -- "$1.md")" 'NR == 1 { $3 = h } { print }' "review/$1.checkfix" > "review/$1.checkfix.tmp" \
    && mv "review/$1.checkfix.tmp" "review/$1.checkfix"
}
fix_once() {   # fix_once <note> <label> — one fix session, its report, the guard and the check
  local fx="review/$1.fixes.md"
  rm -f "$fx" "review/$1.checkfix"
  step fix-note "$1" "$2" || { echo "    the fix session failed — see $LOGS/$1.$2.log"; return 1; }
  RESUME_SID=""
  read_fixes "$fx" && guard_fix "$1" && check_fix "$1" "$2" && guard_fix "$1"
}
drop_resumed_fix() {   # drop_resumed_fix <note> — a resumed fix that did not hold goes to the stash
  rm -f "review/$1.session" "review/$1.checkfix"
  set_aside_step "$1" "failed resumed fix: $1" || { echo "    could not set its edits aside"; return 1; }
  echo "    the resumed fix did not hold: its edits are in git stash; fixing again in a fresh session ($FIX_MODEL)"
}
run_fix() {   # run_fix <note> <label> — resume the session that knows the note, else (or if that fails) a fresh one
  local rc was
  if [ -n "$CHECK_RESUME" ]; then   # the fix is there already, uncommitted; only its check is owed
    CHECK_RESUME=""
    IFS=$'\t' read -r _ was _ < "review/$1.checkfix"
    FIX_WAS_RESUMED="$was"
    read_fixes "review/$1.fixes.md" && guard_fix "$1" && check_fix "$1" "$2" && guard_fix "$1"; rc=$?
    if [ "$rc" -eq 0 ] || [ "$rc" -eq 3 ] || [ "$was" != 1 ]; then return "$rc"; fi
    drop_resumed_fix "$1" || return 1
    FIX_WAS_RESUMED=0; fix_once "$1" "$2"; return
  fi
  FIX_WAS_RESUMED=0
  if warm_session "$1"; then
    echo "    resuming the $R_MODEL session that worked on this note"
    RESUME_SID="$R_SID"; FIX_WAS_RESUMED=1
    fix_once "$1" "$2"; rc=$?
    RESUME_SID=""
    if [ "$rc" -eq 0 ] || [ "$rc" -eq 3 ]; then return "$rc"; fi
    drop_resumed_fix "$1" || return 1
    FIX_WAS_RESUMED=0
  fi
  fix_once "$1" "$2"
}
fix_failed() {   # fix_failed <note> <label> <what run_fix returned> — say what is left behind, and stop
  if [ "$3" -eq 3 ]; then
    echo "  ✗ the fix is kept, uncommitted; run the same command again to resume at its check — stopping."
  else echo "  ✗ fix failed — see review/$1.fixes.md and $LOGS/$1.$2.log; its edits stay uncommitted — stopping."; fi
  exit 1
}
snapshot() { git hash-object -- "$1.md"; git status --porcelain -- ledger; }   # snapshot <note>: to see that an audit edited nothing
set_resume() { printf '%s\t%s\n' "$1" "$2" >> "$RESUME"; }   # set_resume <note> <stage>
take_resume() {   # take_resume <note> — print the stage an interrupted audit resumes at, and forget it
  [ -f "$RESUME" ] || return 0
  awk -F'\t' -v n="$1" '$1 == n { s = $2 } END { if (s != "") print s }' "$RESUME"
  awk -F'\t' -v n="$1" '$1 != n' "$RESUME" > "$RESUME.tmp" && mv "$RESUME.tmp" "$RESUME"
}

# ── The ledger of a note's chapter, one part per session; then its Ṣaḥīḥayn reports.
# review/<note>.ledger-state.txt gets one line per finished part: "NEXT S 3:22" (where the next part
# starts) or "DONE". A long chapter in one session carries every earlier page in every later turn.
ledger_state() { [ -s "review/$1.ledger-state.txt" ] && tail -n 1 "review/$1.ledger-state.txt" || true; }
ledger_chain() {   # ledger_chain <note>
  local n="$1" st="review/$1.ledger-state.txt" nx="review/$1.ledger-next.txt" part=1 from="" line
  line="$(ledger_state "$n")"
  case "$line" in NEXT\ *) from="${line#NEXT }"; part=$(( $(wc -l < "$st") + 1 )) ;; esac
  while :; do
    [ "$part" -le 16 ] || { echo "  ✗ the ledger is still not finished after 16 parts — see $st"; exit 1; }
    echo "  ── 0/6 ledger — part $part${from:+, from $from}"
    begin ledger "$n"; rm -f "$nx"
    STEP_EXTRA="PART SESSION (see the skill): ledger ONE part of the chapter only — at most about 25 pages, ending at one of the chapter's own divisions — then stop. ${from:+Earlier parts are already in ledger/; the packet shows only their headers and the last entries of the latest one. Do not open, re-read or edit them: start at $from, exactly where the last entry shown ends. }When the part is saved and audit.py --ledger passes, write review/$n.ledger-next.txt with exactly one line: 'NEXT S <vol>:<page>' (the first page that still has text not ledgered; the book letter as in the ledger's name) or 'DONE' if the chapter is now ledgered to its last line."
    PACKET_ARGS=(); [ -z "$from" ] || PACKET_ARGS=(--lean)
    if [ "$part" -eq 1 ]; then step ledger "$n"; else step ledger "$n" "ledger-$part"; fi \
      || { echo "  ✗ ledger failed — see $LOGS/$n.ledger*.log"; exit 1; }
    STEP_EXTRA=""; PACKET_ARGS=()
    python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
    line=""; [ ! -s "$nx" ] || IFS= read -r line < "$nx" || [ -n "$line" ] || true
    line="${line%$'\r'}"; line="${line%"${line##*[![:space:]]}"}"
    [[ $line =~ ^(DONE|NEXT\ [SIB]\ [0-9]+:[0-9]+)$ ]] \
      || { echo "  ✗ the ledger session wrote no valid $nx ('NEXT S <vol>:<page>' or 'DONE'): '$line' — see $LOGS/$n.ledger*.log"; exit 1; }
    [ "$line" != "NEXT $from" ] || { echo "  ✗ the ledger session made no progress (still at $from) — stopping."; exit 1; }
    commit_step "$n" ledger || { echo "  ✗ commit failed after the ledger"; exit 1; }
    echo "$line" >> "$st"
    [ "$line" != DONE ] || break
    from="${line#NEXT }"; part=$((part + 1))
  done
}
sahihayn_pass() {   # sahihayn_pass <note> — once per note: ledger the Bukhārī and Muslim reports its chapter names
  local n="$1" rp="review/$1.sahihayn.md" miss
  [ "$SAHIHAYN" != 0 ] || return 0
  miss="$(python3 audit.py --sahihayn "$n" 2> /dev/null | tail -n 1)"
  case "$miss" in MISSING\ none|"") return 0 ;; MISSING\ *) miss="${miss#MISSING }" ;; *) return 0 ;; esac
  # Leave out the numbers an earlier pass has looked at (its report has a line for each).
  miss="$(awk -v rp="$rp" 'BEGIN { while ((getline l < rp) > 0) if (match(l, /[KM] [0-9]+/)) seen[substr(l, RSTART, RLENGTH)] = 1 }
    { for (i = 1; i <= NF; i++) if ($i ~ /^[KM]$/) b = $i; else if (!((b " " $i) in seen)) { out = out (b == last ? " " : (out == "" ? "" : " ") b " ") $i; last = b } } END { print out }' <<< "$miss")"
  [ -n "$miss" ] || return 0
  echo "  ── 0/6 ledger — Ṣaḥīḥayn reports the chapter names ($(echo "$miss" | grep -o '[0-9]\+' | wc -l | tr -d ' ') numbers to look at)"
  begin ledger-sahihayn "$n"
  STEP_EXTRA="ṢAḤĪḤAYN PASS (see the skill): the chapter is already ledgered — do not re-read it and do not edit those ledgers. The editors' notes of its pages, and for a person the chapters of the two books about them, give these ḥadīth numbers: $miss. Ledger the reports among them that tell this note's subject in one new ledger file, and write review/$n.sahihayn.md with one line per number (add to it if it exists)."
  PACKET_ARGS=(--lean)
  step ledger "$n" ledger-sahihayn || { echo "  ✗ the Ṣaḥīḥayn pass failed — see $LOGS/$n.ledger-sahihayn.log"; exit 1; }
  STEP_EXTRA=""; PACKET_ARGS=()
  [ -s "$rp" ] || { echo "  ✗ the Ṣaḥīḥayn pass wrote no $rp — see $LOGS/$n.ledger-sahihayn.log"; exit 1; }
  python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
  echo "    $(grep -c -i 'ledgered' "$rp" || true) report(s) ledgered of $(grep -c . "$rp") looked at"
  commit_step "$n" ledger || { echo "  ✗ commit failed after the Ṣaḥīḥayn pass"; exit 1; }
}

# ── A person's note: the chapters of Subul al-Hudā about the person, then what a reader would still miss.
owed() { python3 audit.py --owed "$1" 2> /dev/null | grep '^S ' | cut -f 1; }   # owed <note> — "S 11:315-317", one per line
chapters_pass() {   # chapters_pass <note> — ledger the chapters about this person, about 25 pages per session
  local n="$1" all take pages ref a b was="" k=0
  [ "$COVERAGE" != 0 ] || return 0
  while all="$(owed "$n")"; [ -n "$all" ]; do
    [ "$all" != "$was" ] || { echo "  ✗ the chapters pass left the same chapters unread: $(paste -sd ',' - <<< "$all")"; exit 1; }
    was="$all"; take=""; pages=0; k=$((k + 1))
    while IFS= read -r ref; do
      a="${ref##*:}"; b="${a#*-}"; a="${a%-*}"
      [ -z "$take" ] || [ $((pages + b - a + 1)) -le 25 ] || break
      take="${take:+$take, }$ref"; pages=$((pages + b - a + 1))
    done <<< "$all"
    echo "  ── 0/6 ledger — chapters about this person: $take"
    begin ledger-chapters "$n"
    STEP_EXTRA="CHAPTERS PASS (see the skill): this person's entry is already ledgered — do not re-read it and do not edit that ledger. Ledger these chapters of Subul al-Hudā about this person, each whole and in a file of its own named 'S <vol>.<first page> $n.md' with '- feeds: $n': $take. (The last page usually also opens the next chapter: stop at its heading.)"
    PACKET_ARGS=(--lean)
    step ledger "$n" "ledger-chapters-$k" || { echo "  ✗ the chapters pass failed — see $LOGS/$n.ledger-chapters-$k.log"; exit 1; }
    STEP_EXTRA=""; PACKET_ARGS=()
    python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
    commit_step "$n" ledger || { echo "  ✗ commit failed after the chapters pass"; exit 1; }
  done
}
coverage_pass() {   # coverage_pass <note> — once per note: find and ledger what docs/coverage.md asks for and no ledger has
  local n="$1" rp="review/$1.coverage.md" hits
  [ "$COVERAGE" != 0 ] && [ ! -s "$rp" ] || return 0
  grep -q '^type: person' "$n.md" || return 0
  if ! grep -qE '^ *- prophet$' "$n.md"; then
    hits="$(python3 audit.py --where "$n" 2> /dev/null | awk '/^CHAPTERS /{print $2}')"
    [ "${hits:-0}" -ge "$COVERAGE_MIN" ] || return 0       # a person the books barely mention: the entry is all there is
  fi
  echo "  ── 0/6 ledger — coverage: what a reader would miss"
  begin ledger-coverage "$n"
  STEP_EXTRA="COVERAGE PASS (see the skill): the note's own sources are already ledgered — do not re-read them and do not edit those ledgers. Go down the packet's 'What a reader expects of this note', find in the books what no ledger entry gives yet, ledger only those passages, and write review/$n.coverage.md with one line per topic."
  step ledger "$n" ledger-coverage || { echo "  ✗ the coverage pass failed — see $LOGS/$n.ledger-coverage.log"; exit 1; }
  STEP_EXTRA=""
  [ -s "$rp" ] || { echo "  ✗ the coverage pass wrote no $rp — see $LOGS/$n.ledger-coverage.log"; exit 1; }
  python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
  echo "    $(grep -c ' have:' "$rp" || true) topic(s) already ledgered, $(grep -c ' ledgered:' "$rp" || true) added, $(grep -c ' silent:' "$rp" || true) the books do not tell"
  commit_step "$n" ledger || { echo "  ✗ commit failed after the coverage pass"; exit 1; }
}
start_redo() {   # start_redo <note> — once per note: forget that it was finished, keep its ledgers
  local n="$1" f
  [ -n "$REDO" ] && [ ! -f "review/$n.redo" ] || return 0
  for f in rewritten.txt verified.txt restyled.txt; do
    [ ! -f "review/$f" ] || { grep -vxF -- "$n" "review/$f" > "review/$f.tmp" || true; mv "review/$f.tmp" "review/$f"; }
  done
  rm -f "review/$n.coverage.md" "review/$n.verify.parts" "review/$n.parts.json"
  date '+%F %H:%M' > "review/$n.redo"
}

# ── Verify: a long note in parts, so that every section is read against its entries.
verify_note() {   # verify_note <note>
  local n="$1" pf="review/$1.verify.parts" np k
  if [ -s "$pf" ] && [ -s "review/$n.parts.json" ]; then np="$(head -n 1 "$pf")"; np="${np#N }"   # an interrupted run's split stands
  else np="$(python3 audit.py --packet "$n" --parts 2> /dev/null | awk '/^PARTS /{print $2}')"; fi
  case "$np" in ''|*[!0-9]*) np=1 ;; esac
  rm -f "review/$n.session"        # an older session, or one that would have seen only a part of the note
  if [ "$np" -le 1 ]; then
    rm -f "$pf" "review/$n.parts.json"
    begin verify-note "$n"
    rm -f "review/$n.verify.md"
    step verify-note "$n" || { echo "  ✗ verify failed — see $LOGS/$n.verify-note.log"; exit 1; }
    [ -s "review/$n.verify.md" ] || { echo "  ✗ the verify wrote no review/$n.verify.md — see $LOGS/$n.verify-note.log"; exit 1; }
    commit_step "$n" verify || { echo "  ✗ commit failed after the verify"; exit 1; }
    return 0
  fi
  [ "$(head -n 1 "$pf" 2> /dev/null)" = "N $np" ] || echo "N $np" > "$pf"
  for k in $(seq 1 "$np"); do
    if grep -qx -- "$k" "$pf"; then echo "  ── 2/6 verify — part $k of $np already committed in an earlier run"; continue; fi
    echo "  ── 2/6 verify — part $k of $np"
    begin verify-part "$n"
    PACKET_ARGS=(--part "$k/$np")
    STEP_EXTRA="PART MODE (see the skill): this is part $k of $np. The packet's Summary names your sections: verify only those, every clause of them, edit only those sections of the note (and the ledgers), and write your report to review/$n.verify.$k.md, not review/$n.verify.md."
    rm -f "review/$n.verify.$k.md"
    step verify-note "$n" "verify-note-$k" || { echo "  ✗ verify failed — see $LOGS/$n.verify-note-$k.log"; exit 1; }
    STEP_EXTRA=""; PACKET_ARGS=()
    [ -s "review/$n.verify.$k.md" ] || { echo "  ✗ the verify wrote no review/$n.verify.$k.md — see $LOGS/$n.verify-note-$k.log"; exit 1; }
    commit_step "$n" verify || { echo "  ✗ commit failed after the verify"; exit 1; }
    echo "$k" >> "$pf"
  done
  python3 - "$n" "$np" << 'PY'
import re, sys
n, np = sys.argv[1], int(sys.argv[2])
cats = ["Overstated", "Misattributed", "Unsupported", "Missing disputes", "Ledger corrections"]
tot, parts, foryou = dict.fromkeys(cats, 0), [], []
for k in range(1, np + 1):
    try: t = open(f"review/{n}.verify.{k}.md", encoding="utf-8").read()
    except OSError: t = f"(part {k} wrote no report — see review/logs/{n}.verify-note-{k}.log)\n"
    for c in cats:
        m = re.search(re.escape(c) + r"\D{0,3}(\d+)", t)
        tot[c] += int(m.group(1)) if m else 0
    head, _, fy = t.partition("\n## For you")
    foryou += [l for l in fy.split("\n")[1:] if l.strip() and not re.match(r"^(none|nothing)\b\.?", l.strip(" -*"), re.I)]
    parts.append(f"## Part {k} of {np}\n\n" + re.sub(r"(?m)^(#{1,5}) ", r"#\1 ", head).strip() + "\n")
open(f"review/{n}.verify.md", "w", encoding="utf-8").write(
    f"# Verification: {n} (in {np} parts)\n"
    + "Supported: counted in each part below · " + " · ".join(f"{c} {tot[c]}" for c in cats) + "\n\n"
    + "\n".join(parts) + "\n## For you\n" + ("\n".join(foryou) if foryou else "None.") + "\n")
PY
  rm -f "$pf" "review/$n.parts.json"
}

# ── Readability: a wording pass after verify, before the blind audit reads the note.
guard_restyle() {   # guard_restyle <note> — the pass may change prose only
  python3 - "$1.md" << 'PY'
import re, subprocess, sys
from collections import Counter
path = sys.argv[1]
old = subprocess.run(["git", "show", "HEAD:" + path], capture_output=True, text=True).stdout
new = open(path, encoding="utf-8").read()
fm = lambda t: (re.match(r"---\n.*?\n---\n", t, re.S) or re.match("", t)).group(0)
defs = lambda t: sorted(l for l in t.split("\n") if re.match(r"\[\^[^\]]+\]:", l))
refs = lambda t: Counter(re.findall(r"\[\^([^\]]+)\](?!:)", t))
heads = lambda t: [l for l in t.split("\n") if l.startswith("#")]
links = lambda t: Counter(x.strip() for x in re.findall(r"\[\[([^\]|#]+)", t))
arab = lambda t: Counter(re.sub(r"\s+", " ", q) for q in re.findall(r"«[^»]*»", t))
bad = []
if fm(old) != fm(new): bad.append("the frontmatter")
if defs(old) != defs(new): bad.append("a footnote definition")
ro, rn = refs(old), refs(new)
if set(ro) != set(rn): bad.append("the set of footnotes used: " + ", ".join(sorted(set(ro) ^ set(rn))[:6]))
if heads(old) != heads(new): bad.append("a heading")
if links(old).keys() != links(new).keys(): bad.append("a link target")
if arab(old) != arab(new): bad.append("an Arabic quotation")
wo, wn = len(old.split()), len(new.split())
if wn < wo * 0.9: bad.append(f"the length ({wo} → {wn} words: content was cut)")
if bad:
    print("    the restyle changed " + "; ".join(bad)); sys.exit(1)
PY
}
restyle_note() {   # restyle_note <note> — once per note, only if its prose needs it
  local n="$1" r
  [ "$RESTYLE" != 0 ] || return 0
  touch review/restyled.txt
  ! grep -qxF -- "$n" review/restyled.txt || return 0
  r="$(python3 audit.py --readability "$n" 2> /dev/null)"
  case "$r" in
    *"RESTYLE yes"*) ;;
    *) echo "  ── restyle — not needed (${r%%$'\n'*})"; echo "$n" >> review/restyled.txt; return 0 ;;
  esac
  echo "  ── restyle (${r%%$'\n'*})"
  begin restyle-note "$n"
  STEP_EXTRA="Do the whole skill, the Readability step included: this note was chosen because its sentences or paragraphs are too long. Wording only — every claim, qualifier, footnote, heading, link and Arabic quotation stays. Apply all your changes in ONE pass (one Write of the note, or one script), never a chain of single Edits."
  step restyle-note "$n" || { echo "  ✗ restyle failed — see $LOGS/$n.restyle-note.log"; exit 1; }
  STEP_EXTRA=""
  if git diff --quiet -- "$n.md"; then   # the note needed the pass and the session left it as it was
    echo "  ✗ the restyle changed nothing — see $LOGS/$n.restyle-note.log. Run again to retry it; to go on without it,"
    echo "    add the note's name to review/restyled.txt (or run with RESTYLE=0)."
    exit 1
  fi
  if guard_restyle "$n"; then
    commit_step "$n" restyle || { echo "  ✗ commit failed after the restyle"; exit 1; }
    echo "    now: $(python3 audit.py --readability "$n" 2> /dev/null | head -n 1)"
  else
    set_aside "discarded restyle: $n" "$n.md" || { echo "  ✗ could not set the restyle aside — stopping."; exit 1; }
    echo "    restyle discarded (kept in git stash): the note is back as verify left it (see $LOGS/$n.restyle-note.log)"
  fi
  echo "$n" >> review/restyled.txt
}

# audit_cycle <note> [<resume stage>] — blind audit → fix (if any finding) → re-audit (if any major)
# → fix of the re-audit's minor findings (if it found any and no major; the first fixes report is kept
# as review/<note>.fixes.1.md).
# Sets RESULT to passed or held, and HELD_WHY. Exits the script on a failed step.
audit_cycle() {
  local n="$1" from="${2:-}" r="review/$1.blind.md" r1="review/$1.blind.1.md" fx="review/$1.fixes.md" fx1="review/$1.fixes.1.md"
  local c1=0 M1=1 m1=0 outcome snap
  RESULT=passed; HELD_WHY=""
  case "$from" in
    fix|after-fix)
      if ! read_tally "$r" > /dev/null; then echo "    (the earlier blind report is missing or unreadable — auditing afresh)"; from=""
      elif [ "$from" = fix ]; then echo "    resuming at the fix, with the blind report already written"
      else echo "    resuming after the fix, which is already committed"; fi ;;
    check)
      if read_tally "$r" > /dev/null; then echo "    resuming at the check of the fix, which is kept, uncommitted"; CHECK_RESUME=1; from=fix
      else echo "  ✗ the blind report behind the kept fix is missing: commit or undo $n.md — stopping."; exit 1; fi ;;
    check2)
      if read_tally "$r" > /dev/null && [ -f "$r1" ]; then echo "    resuming at the check of the second fix, which is kept, uncommitted"; CHECK_RESUME=1; from=fix2
      else echo "  ✗ the re-audit's report behind the kept fix is missing: commit or undo $n.md — stopping."; exit 1; fi ;;
    reaudit) echo "    resuming at the re-audit" ;;
    fix2)
      if read_tally "$r" > /dev/null && [ -f "$r1" ]; then echo "    resuming at the fix of the re-audit's findings, with its report already written"
      else echo "    (the re-audit's report is missing or unreadable — re-auditing)"; from=reaudit; fi ;;
    after-fix2) echo "    the re-audit's findings were already fixed and committed"; return 0 ;;
    "") ;;
    *) echo "    (unknown resume stage '$from' — auditing afresh)"; from="" ;;
  esac
  if [ -n "$CHECK_RESUME" ] && [ -z "$(git status --porcelain -- "$n.md")" ] && grep -xF -- "$n.md" "review/$n.checkfix" > /dev/null; then
    echo "    (the kept fix is no longer in the note — doing the fix again)"
    CHECK_RESUME=""
  fi
  if [ "$from" != reaudit ] && [ "$from" != fix2 ]; then
    if [ -z "$from" ]; then
      echo "  ── $L_AUDIT blind audit"
      rm -f "$r" "$r1" "$fx" "review/$n.fixcheck.md" "review/$n.check.md"   # nothing from an earlier run may sit beside the auditor
      begin audit-note "$n"; snap="$(snapshot "$n")"
      step audit-note "$n" || { echo "  ✗ blind audit failed — see $LOGS/$n.audit-note.log"; exit 1; }
      [ "$(snapshot "$n")" = "$snap" ] || { echo "  ✗ the blind audit changed the note or a ledger, which it must never do — stopping."; exit 1; }
    fi
    read_tally "$r" || { echo "  ✗ blind audit wrote no valid report — see $LOGS/$n.audit-note.log"; exit 1; }
    c1=$T_CLAIMS; M1=$T_MAJOR; m1=$T_MINOR
    echo "    blind audit: $c1 claims checked, $M1 major, $m1 minor"
    if [ $((M1 + m1)) -eq 0 ]; then
      echo "  ── $L_FIX fix — not needed: no findings"
      log_row "$n" 1 "$c1" 0 0 - - - clean
      return 0
    fi
    if [ "$from" != after-fix ]; then
      echo "  ── $L_FIX fix"
      if [ -n "$CHECK_RESUME" ]; then resume_step fix-note "$n"; else begin fix-note "$n"; fi
      run_fix "$n" fix-note || fix_failed "$n" fix-note $?
      echo "    fix: $F_APPLIED applied, $F_REJECTED rejected, $F_DEFERRED deferred"
      outcome=fixed; [ "$M1" -eq 0 ] || outcome="fixed, re-audit"
      log_row "$n" 1 "$c1" "$M1" "$m1" "$F_APPLIED" "$F_REJECTED" "$F_DEFERRED" "$outcome"
      commit_step "$n" fix "$AUDITLOG" || { echo "  ✗ commit failed after the fix"; exit 1; }
    fi
    if [ "$M1" -eq 0 ]; then echo "  ── $L_REAUDIT re-audit — not needed: no major finding"; return 0; fi
  fi
  if [ "$from" != fix2 ]; then
    echo "  ── $L_REAUDIT re-audit (fresh session, blind again)"
    begin audit-note-2 "$n"
    if [ ! -f "$r1" ] && [ -f "$r" ]; then mv "$r" "$r1"; fi   # keep the first report, out of the auditor's way
    rm -f "$r"
    snap="$(snapshot "$n")"
    step audit-note "$n" audit-note-2 || { echo "  ✗ re-audit failed — see $LOGS/$n.audit-note-2.log"; exit 1; }
    [ "$(snapshot "$n")" = "$snap" ] || { echo "  ✗ the re-audit changed the note or a ledger, which it must never do — stopping."; exit 1; }
  fi
  read_tally "$r" || { echo "  ✗ re-audit wrote no valid report — see $LOGS/$n.audit-note-2.log"; exit 1; }
  echo "    re-audit: $T_CLAIMS claims checked, $T_MAJOR major, $T_MINOR minor"
  if [ "$T_MAJOR" -gt 0 ]; then
    RESULT=held
    HELD_WHY="$T_MAJOR major after the re-audit: $(grep -E '^### [0-9]+\. .*MAJOR' "$r" | sed -E 's/^### [0-9]+\. //' | paste -sd ';' - | sed 's/;/; /g') (review/$n.blind.md, .blind.1.md, .fixes.md)"
    log_row "$n" 2 "$T_CLAIMS" "$T_MAJOR" "$T_MINOR" - - - held
  elif [ "$T_MINOR" -eq 0 ]; then
    log_row "$n" 2 "$T_CLAIMS" 0 0 - - - passed
  else
    # The re-audit is a fresh reading and finds minors the first one missed: they are fixed too, not left
    # in a note marked done. No third audit: a held note is decided by majors only, and these are minor.
    echo "  ── $L_REAUDIT fix of the re-audit's $T_MINOR minor finding(s)"
    if [ -n "$CHECK_RESUME" ]; then resume_step fix-note-2 "$n"
    else
      begin fix-note-2 "$n"
      if [ ! -f "$fx1" ] && [ -f "$fx" ]; then mv "$fx" "$fx1"; fi   # keep the first fixes report
    fi
    run_fix "$n" fix-note-2 || fix_failed "$n" fix-note-2 $?
    echo "    fix: $F_APPLIED applied, $F_REJECTED rejected, $F_DEFERRED deferred"
    log_row "$n" 2 "$T_CLAIMS" 0 "$T_MINOR" "$F_APPLIED" "$F_REJECTED" "$F_DEFERRED" "passed, fixed"
    commit_step "$n" fix "$AUDITLOG" || { echo "  ✗ commit failed after the fix"; exit 1; }
  fi
}

recover() {   # tidy up after a run that was interrupted or failed mid-step
  local l st head nt stage=""
  for l in "$(git rev-parse --git-path index.lock)" "$(git rev-parse --git-path HEAD.lock)"; do
    if [ -e "$l" ] && ! pgrep -x git > /dev/null 2>&1; then
      rm -f "$l" && echo "Removed a stale $l left by an interrupted run."
    fi
  done
  [ -f "$STATE" ] || return 0
  IFS=$'\t' read -r st head nt < "$STATE" || true
  echo "The last run stopped during '$st' of: $nt"
  if [ "$st" = check-fix ]; then   # the fix stands; only its check did not finish
    local label=""
    [ ! -f "review/$nt.checkfix" ] || IFS=$'\t' read -r label _ < "review/$nt.checkfix" || true
    case "$label" in
      fix-note) stage=check ;;
      fix-note-2) stage=check2 ;;
      *) st=fix-note ;;   # no record of it: treat it as an interrupted fix
    esac
    if [ -n "$stage" ]; then
      echo "  Its fix is kept, uncommitted, and it resumes at the check."
      set_resume "$nt" "$stage"; rm -f "$STATE" "$BASELINE" "$STEPLOGS"; return 0
    fi
  fi
  # A state left by an earlier version of this script has no baseline: then the note, the ledgers and the
  # deferred log go aside, as that version did.
  [ "$(head -n 1 "$BASELINE" 2> /dev/null)" = "$(printf '%s\t%s' "$head" "$nt")" ] || rm -f "$BASELINE"
  if [ -n "$(step_files "$nt" | grep -vx link_names.json)" ]; then
    if set_aside_step "$nt" "interrupted $st: $nt"; then
      echo "  Its unfinished, uncommitted edits were set aside in git stash (see: git stash list)."
      echo "  The note and the ledgers are back at their last commit."
    else
      echo "  Could not set its uncommitted edits aside — check 'git status' before going on."; exit 1
    fi
  fi
  # An audit-log row is committed with the step that completes it; an uncommitted one is from the
  # interrupted step and will be written again when that step is redone.
  if [ -n "$(git status --porcelain -- "$AUDITLOG")" ]; then
    if git ls-files --error-unmatch -- "$AUDITLOG" > /dev/null 2>&1; then git checkout -q -- "$AUDITLOG"; else rm -f "$AUDITLOG"; fi
    echo "  Its uncommitted row in $AUDITLOG was dropped; it is written again when the step is redone."
  fi
  case "$st" in
    rewrite-note)
      if committed rewrite "$head" "$nt"; then
        grep -qxF -- "$nt" review/rewritten.txt || echo "$nt" >> review/rewritten.txt
        echo "  Its rewrite had already been committed, so it resumes at verify."
      fi ;;
    verify-note)
      if [ -z "$ONLY" ] && committed verify "$head" "$nt"; then
        grep -qxF -- "$nt" review/verified.txt || echo "$nt" >> review/verified.txt
        echo "  Its verify had already been committed, so it resumes at the blind audit."
      fi ;;
    fix-note)
      if committed fix "$head" "$nt"; then
        stage=after-fix; echo "  Its fix had already been committed, so it resumes after the fix."
      else
        stage=fix; echo "  It resumes at the fix, from the blind report already written."
      fi ;;
    ledger)
      # A part whose ledger was committed but not yet recorded: record it, so the next part starts after it.
      if committed ledger "$head" "$nt" && [ -s "review/$nt.ledger-next.txt" ]; then
        l="$(head -n 1 "review/$nt.ledger-next.txt")"; l="${l%$'\r'}"
        if [[ $l =~ ^(DONE|NEXT\ [SIB]\ [0-9]+:[0-9]+)$ ]] && [ "$l" != "$(ledger_state "$nt")" ]; then
          echo "$l" >> "review/$nt.ledger-state.txt"; echo "  Its last ledger part had already been committed ($l)."
        fi
      else
        echo "  The ledger resumes at the part that was interrupted."
      fi ;;
    ledger-sahihayn)
      committed ledger "$head" "$nt" || rm -f "review/$nt.sahihayn.md"
      echo "  The Ṣaḥīḥayn pass is done again if it had not been committed." ;;
    ledger-chapters) echo "  The chapters about this person that were not committed are read again." ;;
    ledger-coverage)
      committed ledger "$head" "$nt" || rm -f "review/$nt.coverage.md"
      echo "  The coverage pass is done again if it had not been committed." ;;
    verify-part) echo "  The verify resumes at the part that was interrupted." ;;
    restyle-note)
      if committed restyle "$head" "$nt"; then
        grep -qxF -- "$nt" review/restyled.txt 2> /dev/null || echo "$nt" >> review/restyled.txt
        echo "  Its restyle had already been committed, so it resumes at the blind audit."
      else
        echo "  The restyle is done again."
      fi ;;
    audit-note-2) stage=reaudit; echo "  It resumes at the re-audit." ;;
    fix-note-2)
      if committed fix "$head" "$nt"; then
        stage=after-fix2; echo "  The fix of its re-audit's findings had already been committed, so it resumes at the checks."
      else
        stage=fix2; echo "  It resumes at the fix of the re-audit's findings, from the report already written."
      fi ;;
    audit-note) echo "  The blind audit starts again from the beginning." ;;
  esac
  [ -z "$stage" ] || set_resume "$nt" "$stage"
  rm -f "$STATE" "$BASELINE" "$STEPLOGS"
}
committed() {   # committed <verb> <HEAD when the step began> <note> — has the queue committed that step of that note?
  git log --format=%s "$2..HEAD" 2> /dev/null | grep -xF -- "vault backup: $1 $3" > /dev/null
}
begin() {   # begin <step> <note>
  local head
  on_queue_branch
  rm -f "$STEPLOGS"
  # Between steps the note is always committed: an edit now is someone else's and must not go into a commit.
  [ -z "$(git status --porcelain -- "$2.md")" ] || { echo "  ✗ $2.md has uncommitted edits that are not this run's: commit or undo them, then run again — stopping."; exit 1; }
  head="$(git rev-parse HEAD)"
  take_baseline "$head" "$2"
  printf '%s\t%s\t%s\n' "$1" "$head" "$2" > "$STATE"
}
set_state() {   # set_state <step> <note> — rename the running step; its starting commit and baseline stand
  local head=""
  [ ! -f "$STATE" ] || IFS=$'\t' read -r _ head _ < "$STATE" || true
  printf '%s\t%s\t%s\n' "$1" "${head:-$(git rev-parse HEAD)}" "$2" > "$STATE"
}
resume_step() {   # resume_step <fix label> <note> — take up a kept fix: its files are the step's, others edited since are not
  local f head files=()
  { read -r _; while IFS= read -r f; do files+=("$f"); done; } < "review/$2.checkfix"
  head="$(git rev-parse HEAD)"
  take_baseline "$head" "$2" ${files[@]+"${files[@]}"}
  printf '%s\t%s\t%s\n' check-fix "$head" "$2" > "$STATE"
}
pending_check() {   # pending_check <note> — is there a kept fix waiting for its check, and the note as the run left it?
  local stage h=""
  [ -z "$ONLY" ] || [ "$ONLY" = audit-note ] || return 1
  stage="$(awk -F'\t' -v n="$1" '$1 == n { s = $2 } END { print s }' "$RESUME" 2> /dev/null)"
  case "$stage" in check|check2) ;; *) return 1 ;; esac
  [ -f "review/$1.checkfix" ] || return 1
  IFS=$'\t' read -r _ _ h < "review/$1.checkfix" || true
  [ "$h" = - ] || [ "$h" = "$(git hash-object -- "$1.md")" ]
}
CHECK_RESUME=""; FIX_WAS_RESUMED=0

trap 'echo; echo "Interrupted. Run the same command again to resume: finished notes are skipped and anything half-written is set aside first."; exit 130' INT TERM
recover

# Step labels: the numbering differs with what a note goes through.
if [ -z "$ONLY" ]; then L_AUDIT=3/6; L_FIX=4/6; L_REAUDIT=5/6; L_CHECKS=6/6
elif [ "$ONLY" = audit-note ]; then L_AUDIT=1/4; L_FIX=2/4; L_REAUDIT=3/4; L_CHECKS=4/4
else L_CHECKS=2/2; fi

total=0; todo=0; held=0
while IFS= read -r line || [ -n "$line" ]; do
  n="$(trim "$line")"; case "$n" in ""|\#*) continue ;; esac
  total=$((total + 1))
  if grep -qxF -- "$n" "$DONE"; then :; elif is_held "$n"; then held=$((held + 1)); else todo=$((todo + 1)); fi
done < "$QUEUE"
echo "Queue: $QUEUE — $total notes, $((total - todo - held)) already done, $held held, $todo to do. Agent: $AGENT."
echo "Models: ledger $LEDGER_MODEL, rewrite $REWRITE_MODEL, verify $VERIFY_MODEL, restyle $RESTYLE_MODEL, blind audit $AUDIT_MODEL, fix $([ "$FIX_RESUME" != 0 ] && [ "$AGENT" = claude ] && echo "by the resumed verify session, else ")$FIX_MODEL, check of the fix $([ "$FIX_CHECK" != 0 ] && echo "$CHECK_MODEL" || echo off)."
echo "Commits as: $GIT_NAME <$GIT_EMAIL>"
if [ "$AGENT" = claude ]; then
  if [ "$BILLING" = api ]; then echo "Billing: API key (ANTHROPIC_API_KEY) — $(spent_line)."
  elif [ -n "$BUDGET" ]; then echo "Billing: subscription login — $(spent_line). The figure is the API-rate estimate of every session, including what the plan covers, so the cap is conservative."
  else echo "Billing: subscription login."; fi
  if [ -n "$BUDGET" ]; then echo "Budget: no note is started with less than \$$NOTE_RESERVE left; each step is capped at \$$STEP_CAP, or at what is left."
  elif [ "$BILLING" = api ]; then echo "WARNING: no BUDGET is set, so nothing here caps what this run spends."; fi
fi
if [ "$ONLY" = audit-note ]; then echo "Each note: blind audit → fix (if it found anything) → re-audit (if it found a major error) → checks. (Done-list: $DONE)"
elif [ -n "$ONLY" ]; then echo "Each note: $ONLY only, then checks. (Done-list: $DONE)"
else echo "Each note: ledger (only if its own is missing) (in parts if the chapter is long; then its Ṣaḥīḥayn reports; for a person also the chapters about them and a search for what the note would lack) → rewrite → verify (in parts if the note is long) → restyle (if its prose is heavy) → blind audit → fix, with a check of what it changed → re-audit → fix of its minors (the last three only if needed) → checks."; fi
[ "$held" -eq 0 ] || echo "Held notes are skipped until their line is deleted from $HELD."
[ -n "$QUIET" ] || [ "$JOBS" -gt 1 ] || echo "Lines below are the session's actions as they happen; full reports go to $LOGS/."

# ── Side by side: each note in its own checkout, by a child run of this script (see the top of the file).
WORK="${QUEUE_WORK:-${XDG_STATE_HOME:-$HOME/.local/state}/nabiwiki-queue}/$(printf '%s' "$PWD" | git hash-object --stdin | cut -c1-8)"
work_id() { printf '%s' "$1" | git hash-object --stdin | cut -c1-12; }
pages_of() {   # pages_of <note> — "S2:160 S2:161 …": the source pages it would have to ledger itself, from its packet
  python3 audit.py --packet "$1" > /dev/null 2>&1 || return 0
  python3 - "review/$1.packet.md" << 'PY'
import re, sys
t = open(sys.argv[1], encoding="utf-8").read()
out = []
for part in re.split(r"(?m)^(?=━+ )", t):
    if part.lstrip("━ ").startswith("Source pages not yet ledgered"):
        out += [(b, v, p, p) for b, v, p in re.findall(r"(?m)^═+ (.+?) (\d+):(\d+) ═+", part)]
    elif part.lstrip("━ ").startswith("Long chapters"):
        out += re.findall(r"(?m)^- (.+?) (\d+):(\d+)[–-](\d+) \(", part)
    elif part.lstrip("━ ").startswith("Chapters about this person"):
        out += [("Subul", v, p, q or p) for v, p, q in re.findall(r"(?m)^- S (\d+):(\d+)(?:-(\d+))? — .*NOT YET LEDGERED", part)]
print(" ".join(dict.fromkeys(f"{b.split()[0]}{v}:{n}" for b, v, p, q in out for n in range(int(p), int(q) + 1))))
PY
}
overlap() { [ -n "$1" ] && [ -n "$2" ] && [ -n "$(printf '%s\n' $1 $2 | sort | uniq -d | head -n 1)" ]; }   # overlap <pages> <pages>
make_checkout() {   # make_checkout <note> <dir> <branch> — a new one, with the note's scratch state so far
  local n="$1" dir="$2" f
  mkdir -p "$WORK"; git worktree prune
  if git show-ref --verify -q "refs/heads/$3"; then git worktree add -q "$dir" "$3"; else git worktree add -q -b "$3" "$dir" drafts; fi || return 1
  mkdir -p "$dir/review/logs"
  for f in "review/$n".*; do [ ! -f "$f" ] || cp -p "$f" "$dir/review/"; done
  for f in rewritten.txt verified.txt restyled.txt; do
    if [ -f "review/$f" ] && grep -qxF -- "$n" "review/$f"; then printf '%s\n' "$n" >> "$dir/review/$f"; fi
  done
  rm -f "$dir/review/$n.session"     # a session belongs to the folder it ran in
  [ ! -f "$RESUME" ] || awk -F'\t' -v n="$n" '$1 == n' "$RESUME" > "$dir/$RESUME"
  # The index of the books takes a while to build and is keyed to their file times: hand both over.
  if [ -f sources/.index_cache.json ]; then
    for f in sources/*.epub; do [ ! -f "$dir/$f" ] || touch -r "$f" "$dir/$f"; done
    cp -p sources/.index_cache.json "$dir/sources/"
  fi
}
merge_note() {   # merge_note <note> <dir> <branch> — bring a finished note into drafts and remove its checkout
  local n="$1" dir="$2" f
  case "$(git branch --show-current)" in
    drafts|queue/*) ;;
    *) echo "    ✗ the checkout is no longer on drafts — not merging there."; return 1 ;;
  esac
  printf 'docs/*.txt merge=nabiqueue\ndocs/*.tsv merge=nabiqueue\ndocs/*.md merge=nabiqueue\nledger/*.md merge=nabiqueue\nlink_names.json merge=nabiqueue\nsite_search.json merge=nabiqueue\n/*.md merge=nabiqueue\n' > "$WORK/attributes"
  if ! gitc -c core.attributesFile="$WORK/attributes" -c merge.nabiqueue.driver='python3 queue_merge.py %O %A %B %P' \
       merge -q --no-edit -m "vault backup: merge $n" "$3" > "$WORK/merge.out" 2>&1; then
    sed 's/^/    /' "$WORK/merge.out" | head -n 8
    git merge --abort 2> /dev/null
    return 1
  fi
  for f in "$dir/review/$n".*; do [ ! -f "$f" ] || cp -p "$f" review/; done
  for f in "$dir/review/logs/$n".*; do [ ! -f "$f" ] || cp -p "$f" "$LOGS/"; done
  for f in rewritten.txt verified.txt restyled.txt; do   # so that a held note, tried again, goes on at its audit
    if grep -qxF -- "$n" "$dir/review/$f" 2> /dev/null && ! grep -qxF -- "$n" "review/$f" 2> /dev/null; then printf '%s\n' "$n" >> "review/$f"; fi
  done
  if git worktree remove "$dir" 2> /dev/null; then git branch -q -d "$3"; rm -f "$dir.txt" "$dir.out" "$dir.rc"; else echo "    (could not remove its checkout, which holds files of its own: $dir)"; fi
}
say_new() {   # say_new <slot> — print what the slot's run has reported since the last look
  local out="${S_DIR[$1]}.out" now
  now=$(wc -l < "$out" 2> /dev/null | tr -d ' '); [ "${now:-0}" -gt "${S_SEEN[$1]}" ] || return 0
  sed -n "$(( S_SEEN[$1] + 1 )),${now}p" "$out" | { grep -E '^  ' || true; } | { grep -vE '^      ' || true; } | sed "s|^|[${S_NOTE[$1]//|/ }] |"
  S_SEEN[$1]=$now
}
stop_all() {   # every child has a process group of its own, so this reaches its Claude session too
  local k
  trap '' INT TERM
  for k in "${!S_PID[@]}"; do [ -z "${S_NOTE[$k]}" ] || kill -TERM -- "-${S_PID[$k]}" 2> /dev/null; done
  wait
  echo; echo "Interrupted. Run the same command again: notes that were under way resume in their own checkouts ($WORK)."
  exit 130
}
run_side_by_side() {
  local pending=() apart=() line n k id dir src="" busy=0 started=0 merged=0 nheld=0 failed=0 stop="" rc pick i waiting t0
  S_NOTE=(); S_PID=(); S_DIR=(); S_SEEN=(); S_SRC=(); S_AT=()
  while IFS= read -r line || [ -n "$line" ]; do
    n="$(trim "$line")"; case "$n" in ""|\#*) continue ;; esac
    grep -qxF -- "$n" "$DONE" && continue
    is_held "$n" && continue
    pending+=("$n")
  done < "$QUEUE"
  for ((k = 0; k < JOBS; k++)); do S_NOTE[$k]=""; S_PID[$k]=""; done
  if [ -n "$(git status --porcelain -- .claude/skills CLAUDE.md audit.py chapters.py chapter_names.json link_notes.py link_names.json fix_check.py ledger docs)" ]; then
    echo "Note: skills, tools, ledgers or docs have uncommitted changes here; the sessions work from the last commit and will not see them."
  fi
  # Every checkout starts from drafts: a fault there would fail each note after its last step.
  if ! python3 audit.py --no-content > /dev/null; then
    echo "The checks fail in drafts, so no note is started. Run: python3 audit.py --no-content"; return 1
  fi
  echo "Up to $JOBS notes at a time, each in its own checkout under $WORK. Full output: the .out file beside it."
  t0=$(date +%s); trap stop_all INT TERM
  while :; do
    # Start what there is room for.
    waiting=""
    while [ -z "$stop" ] && [ "$busy" -lt "$JOBS" ] && [ ${#pending[@]} -gt 0 ]; do
      if [ "$LIMIT" -gt 0 ] && [ "$started" -ge "$LIMIT" ]; then stop="Reached LIMIT=$LIMIT."; break; fi
      if [ -n "$BUDGET" ] && less "$(left)" "$(awk -v r="$NOTE_RESERVE" -v b="$busy" 'BEGIN { print r * (b + 1) }')"; then
        [ "$busy" -gt 0 ] || stop="Budget: $(spent_line) — less than \$$NOTE_RESERVE left, so no further note is started."
        waiting=1; break                 # with notes running: look again when one has finished
      fi
      pick=-1
      for i in "${!pending[@]}"; do
        [ -n "$ONLY" ] || src="$(pages_of "${pending[$i]}")"; pick=$i
        for k in "${!S_NOTE[@]}"; do if [ -n "${S_NOTE[$k]}" ] && overlap "$src" "${S_SRC[$k]}"; then pick=-1; fi; done
        # Nor beside a note that could not be merged: its ledgers are not in drafts yet.
        for k in ${apart[@]+"${apart[@]}"}; do if overlap "$src" "$k"; then pick=-1; fi; done
        [ "$pick" -lt 0 ] || break
      done
      [ "$pick" -ge 0 ] || break         # every note left shares source pages with a running one
      n="${pending[$pick]}"; unset "pending[$pick]"; pending=(${pending[@]+"${pending[@]}"})
      [ -f "$n.md" ] || { stop="No such note: '$n'. (Names are the file names without .md.)"; failed=$((failed + 1)); break; }
      [ -z "$(git status --porcelain -- "$n.md")" ] || { stop="$n.md has uncommitted changes here: commit or undo them first."; failed=$((failed + 1)); break; }
      for ((k = 0; k < JOBS; k++)); do [ -n "${S_NOTE[$k]}" ] || break; done
      id="$(work_id "$n")"; dir="$WORK/$id"
      if [ -e "$dir/.git" ]; then echo "[$n] resuming in its checkout   $(date '+%H:%M')"
      else
        make_checkout "$n" "$dir" "queue/$id" || { stop="Could not make a checkout for $n in $dir."; failed=$((failed + 1)); break; }
        echo "[$n] started   $(date '+%H:%M')"
      fi
      printf '%s\n' "$n" > "$dir.txt"; rm -f "$dir.rc"; : > "$dir.out"
      set -m                             # a process group for each child, so that it can be stopped whole
      ( QUEUE_WORKER="$dir" QUEUE_SPEND="$PWD/$SPEND" QUEUE_SHARE="$JOBS" JOBS=1 LIMIT=0 bash "$SELF" "$dir.txt" > "$dir.out" 2>&1 < /dev/null
        echo $? > "$dir.rc.tmp"; mv "$dir.rc.tmp" "$dir.rc" ) &
      S_PID[$k]=$!; set +m
      S_NOTE[$k]="$n"; S_DIR[$k]="$dir"; S_SEEN[$k]=0; S_SRC[$k]="$src"; S_AT[$k]=$(date +%s)
      busy=$((busy + 1)); started=$((started + 1))
    done
    [ "$busy" -gt 0 ] || break
    sleep "${QUEUE_POLL:-2}"
    for ((k = 0; k < JOBS; k++)); do
      n="${S_NOTE[$k]}"; [ -n "$n" ] || continue
      dir="${S_DIR[$k]}"; say_new "$k"
      if [ -f "$dir.rc" ]; then rc="$(cat "$dir.rc")"
      elif kill -0 "${S_PID[$k]}" 2> /dev/null; then continue
      else sleep 1; rc="$(cat "$dir.rc" 2> /dev/null || echo 137)"; fi
      say_new "$k"; S_NOTE[$k]=""; busy=$((busy - 1))
      if [ "$rc" -ne 0 ]; then
        failed=$((failed + 1)); stop="${stop:-$n failed, so no further note is started.}"
        echo "[$n] ✗ stopped (exit $rc). Its checkout is kept, and the next run resumes it there: $dir"
        tail -n 4 "$dir.out" | sed 's/^/    /'
      elif ! grep -qxF -- "$n" "$dir/$DONE" && ! awk -F'\t' -v n="$n" '$1 == n { f = 1 } END { exit !f }' "$dir/$HELD" 2> /dev/null; then
        stop="${stop:-$n stopped before it was finished (the budget); the next run resumes it.}"
      elif ! merge_note "$n" "$dir" "queue/$(work_id "$n")"; then
        # The others go on: only this note's commits are left out. Three of them mean that something is wrong.
        failed=$((failed + 1)); apart+=("${S_SRC[$k]}")
        [ ${#apart[@]} -lt 3 ] || stop="${stop:-Three notes could not be merged, so no further note is started.}"
        echo "[$n] ✗ finished, but its commits could not be merged into drafts. They are safe on the branch queue/$(work_id "$n"); run again to retry, or merge it by hand."
      else
        ! is_held "$n" || nheld=$((nheld + 1))
        merged=$((merged + 1))
        echo "[$n] merged into drafts, $(( ($(date +%s) - S_AT[k]) / 60 )) min   $(date '+%H:%M')"
        if ! { python3 audit.py --no-content && python3 audit.py --ledger; } > /dev/null; then
          failed=$((failed + 1)); stop="The checks fail in drafts after merging $n: run python3 audit.py --no-content and --ledger."
          echo "[$n] ✗ $stop"
        fi
      fi
    done
  done
  trap - INT TERM
  echo
  [ -z "$stop" ] || echo "$stop"
  echo "Queue finished: $merged notes merged in $(( ($(date +%s) - t0) / 60 )) min ($nheld held — see $HELD; $failed failed). Reports: review/<note>.verify.md, .blind.md, .fixes.md, .check.md. Nothing pushed — run: git push origin drafts"
  if [ "$BILLING" = api ] || [ -n "$BUDGET" ]; then echo "$(spent_line) — details: ./rewrite-queue.sh --spend"; fi
  [ "$failed" -eq 0 ]
}
if [ "$JOBS" -gt 1 ]; then
  [ -s "$SPEND" ] || printf 'timestamp\tnote\tstep\tmodel\tbilling\tcost_usd\toutcome\n' > "$SPEND"
  run_side_by_side; exit $?
elif [ -z "$WORKER" ] && [ -d "$WORK" ]; then
  for f in "$WORK"/*/; do
    [ ! -e "$f.git" ] || echo "Note: an unfinished note has its own checkout: $(cat "${f%/}.txt" 2> /dev/null). Run with JOBS=2 or more to resume it there; this run would start it afresh."
  done
fi

i=0; nheld=0; nskipped=0; started=$(date +%s)
while IFS= read -r line || [ -n "$line" ]; do
  note="$(trim "$line")"
  case "$note" in ""|\#*) continue ;; esac
  grep -qxF -- "$note" "$DONE" && continue
  is_held "$note" && continue
  if [ "$LIMIT" -gt 0 ] && [ "$i" -ge "$LIMIT" ]; then echo; echo "Reached LIMIT=$LIMIT — stopping here."; break; fi
  if [ -z "$WORKER" ] && [ -n "$BUDGET" ] && less "$(left)" "$NOTE_RESERVE"; then
    echo; echo "Budget: $(spent_line) — less than \$$NOTE_RESERVE left, so no further note is started."; break
  fi
  if [ -f "$note.md" ] && [ -n "$(git status --porcelain -- "$note.md")" ] && ! pending_check "$note"; then
    echo; echo "── skipped: $note.md has uncommitted changes here: commit or undo them, then run again."
    nskipped=$((nskipped + 1)); continue
  fi
  i=$((i + 1))
  [ -f "$note.md" ] || { echo "No such note: '$note' — stopping. (Names are the file names without .md.)"; exit 1; }
  echo
  echo "══ [$i/$todo] $note   $(date '+%H:%M')"
  before=$(git rev-parse --short HEAD)
  RESULT=passed; HELD_WHY=""
  start_redo "$note"
  from="$(take_resume "$note")"

  if [ -n "$ONLY" ] && [ "$ONLY" != audit-note ]; then
    echo "  ── $ONLY"
    begin "$ONLY" "$note"
    step "$ONLY" "$note" || { echo "  ✗ $ONLY failed — see $LOGS/$note.$ONLY.log"; exit 1; }
    commit_step "$note" "${ONLY%-note}" || { echo "  ✗ commit failed after $ONLY"; exit 1; }
  else
    if [ -n "$ONLY" ]; then :   # ONLY=audit-note: the note was finished before; straight to the audit
    elif grep -qxF -- "$note" review/verified.txt; then
      echo "  ── 1/6 rewrite, 2/6 verify — already committed in an earlier run; resuming at the blind audit"
      [ -n "$from" ] || restyle_note "$note"
    else
      if grep -qxF -- "$note" review/rewritten.txt; then
        echo "  ── 1/6 rewrite — already committed in an earlier run; resuming at verify"
      else
        # The note's own ledger, if it has none (or one that an earlier run left part-built), in sessions of
        # its own (they may run on a cheaper model); then the Ṣaḥīḥayn reports its chapter names.
        case "$(ledger_state "$note")" in
          NEXT\ *) ledger_chain "$note" ;;
          *) if python3 audit.py --packet "$note" > /dev/null 2>&1 && grep -q '\*\*Own ledgers:\*\* none' "review/$note.packet.md"; then
               ledger_chain "$note"
             fi ;;
        esac
        chapters_pass "$note"
        sahihayn_pass "$note"
        coverage_pass "$note"
        echo "  ── 1/6 rewrite"
        begin rewrite-note "$note"
        unwritten="$(git hash-object -- "$note.md")"
        step rewrite-note "$note" || { echo "  ✗ rewrite failed — see $LOGS/$note.rewrite-note.log"; exit 1; }
        # A REDO rewrite may find a finished note has nothing to add; otherwise an untouched note is a failed step.
        if [ -z "$REDO" ] && [ "$(git hash-object -- "$note.md")" = "$unwritten" ]; then
          echo "  ✗ the rewrite left the note as it was — see $LOGS/$note.rewrite-note.log. Run again to retry it; if the note"
          echo "    is in fact already rewritten, add its name to review/rewritten.txt."
          exit 1
        fi
        commit_step "$note" rewrite || { echo "  ✗ commit failed after the rewrite"; exit 1; }
        echo "$note" >> review/rewritten.txt
      fi
      echo "  ── 2/6 verify"
      verify_note "$note"
      echo "$note" >> review/verified.txt
      restyle_note "$note"
    fi
    audit_cycle "$note" "$from"
  fi
  echo "  ── $L_CHECKS checks"
  python3 audit.py --no-content > /dev/null && python3 audit.py --ledger > /dev/null \
    || { echo "  ✗ audit fails after $note — stopping. Run: python3 audit.py --no-content"; exit 1; }
  flags=$(python3 audit.py --note "$note" | awk '/CONTENT TRIAGE/{f=1;next} f && $2 ~ /^[0-9]+$/ {s+=$2} END{print s+0}')
  record=("$DONE")
  if [ "$RESULT" = held ]; then
    [ -s "$HELD" ] || printf '# note\tdate\treason — delete a line to let the queue try that note again\n' > "$HELD"
    printf '%s\t%s\t%s\n' "$note" "$(date '+%F %H:%M')" "$HELD_WHY" >> "$HELD"
    record=("$HELD"); nheld=$((nheld + 1))
  else
    echo "$note" >> "$DONE"
    if [ -z "$ONLY" ]; then grep -qxF -- "$note" "$AUDITED" 2> /dev/null || echo "$note" >> "$AUDITED"; record+=("$AUDITED"); fi
  fi
  if [ -z "$ONLY" ] || [ "$ONLY" = audit-note ]; then record+=("$AUDITLOG"); fi
  rm -f "$STATE" "$BASELINE" "$STEPLOGS"
  # Record it in git with the note's last commit, so a collaborator who pulls skips it too.
  verb=done; [ "$RESULT" = held ] && verb=held
  on_queue_branch
  git add -- "${record[@]}" && gitc commit -q -m "vault backup: $verb $note" -- "${record[@]}" \
    || echo "    (could not commit ${record[*]} — commit it by hand)"

  if [ "$RESULT" = held ]; then
    echo "  ✗ held — a major finding survived the re-audit; recorded in $HELD, going on with the next note."
    echo "    $HELD_WHY"
  else
    echo "  ✓ done. Commits: $(git log --oneline "$before..HEAD" | wc -l | tr -d ' ')   audit flags on the note: $flags"
  fi
  report="review/$note.verify.md"
  if [ -n "$ONLY" ]; then :
  elif [ -f "$report" ]; then
    grep -m1 -E '^Supported' "$report" | sed 's/^/    /'
    awk '/^## For you/{f=1;next} f && NF' "$report" | sed 's/^/    for you: /'
  else
    echo "    (no verify report was written — check $LOGS/$note.verify-note.log)"
  fi
  if [ -z "$ONLY" ] || [ "$ONLY" = audit-note ]; then
    [ ! -f "review/$note.fixes.md" ] || awk '/^## For the owner/{f=1;next} /^## /{f=0} f && NF && !/^None\.?$/' "review/$note.fixes.md" | sed 's/^/    for you (audit): /'
  fi
  if [ "$BILLING" = api ] || [ -n "$BUDGET" ]; then echo "    $(spent_line)"; fi
done < "$QUEUE"

mins=$(( ($(date +%s) - started) / 60 ))
echo
echo "Queue finished: $i notes in $mins min ($nheld held — see $HELD$([ "$nskipped" -eq 0 ] || echo "; $nskipped skipped for uncommitted changes")). Reports: review/<note>.verify.md, .blind.md, .fixes.md. Nothing pushed — run: git push origin drafts"
if [ "$BILLING" = api ] || [ -n "$BUDGET" ]; then echo "$(spent_line) — details: ./rewrite-queue.sh --spend"; fi
