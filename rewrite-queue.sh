#!/usr/bin/env bash
# Rewrite, verify and blind-audit a list of notes with Claude Code (or GitHub Copilot CLI), one fresh
# session per step.
#
#   ./rewrite-queue.sh                 # reads review/queue.txt — one note name per line, # for comments
#   MODEL=opus ./rewrite-queue.sh big.txt
#   QUIET=1 ./rewrite-queue.sh         # one line per step instead of live progress
#   LIMIT=10 ./rewrite-queue.sh docs/rewrite-order.txt   # the next ten notes of the full list
#   AUDIT_MODEL=opus FIX_MODEL=sonnet ./rewrite-queue.sh  # models for the blind audit and its fix
#                                      # (per-step: LEDGER_MODEL REWRITE_MODEL VERIFY_MODEL RESTYLE_MODEL AUDIT_MODEL FIX_MODEL)
#   RESTYLE=0 SAHIHAYN=0 ./rewrite-queue.sh list.txt   # leave out the readability pass / the Ṣaḥīḥayn pass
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
#
# The ledger of a long chapter is built one part per session (review/<note>.ledger-state.txt records the
# page reached), then one session ledgers the Bukhārī and Muslim reports the chapter's pages name
# (review/<note>.sahihayn.md). A long note is verified in parts (python3 audit.py --packet <note> --parts),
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
#
# Finished notes are recorded in docs/queue-done.txt, which is tracked in git, so a note finished on one
# machine is skipped on every other after a pull. Notes that have passed the blind audit, by either route,
# are also in docs/queue-done.audit-note.txt (the done-list of ONLY=audit-note). It stops at the first
# failure (a held note is not a failure).
# Commits carry your own git name and email (git config user.name / user.email), or COMMIT_NAME and
# COMMIT_EMAIL if set; only if neither is set does it reuse the last commit's author.
# Nothing is pushed: push drafts yourself when the batch is done (git push origin drafts).
set -u -o pipefail
cd "$(dirname "$0")"
SPEND=review/spend.tsv                 # one row per Claude session: what it cost and who was billed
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
AUDIT_MODEL="${AUDIT_MODEL:-opus}"     # the blind audit: the reading that must catch what the others missed
FIX_MODEL="${FIX_MODEL:-$AUDIT_MODEL}" # applies the blind report
EFFORT="${EFFORT:-}"                   # EFFORT=medium ./rewrite-queue.sh — passed to claude --effort if set
AGENT="${AGENT:-claude}"               # claude | copilot
case "$AGENT" in
  claude) command -v claude > /dev/null || { echo "Claude Code (claude) is not installed — stopping."; exit 1; } ;;
  copilot)
    command -v copilot > /dev/null || { echo "GitHub Copilot CLI (copilot) is not installed — see docs/collaborating.md."; exit 1; }
    for m in "$LEDGER_MODEL" "$REWRITE_MODEL" "$VERIFY_MODEL" "$RESTYLE_MODEL" "$AUDIT_MODEL" "$FIX_MODEL"; do
      case "$m" in sonnet|opus|haiku) echo "With AGENT=copilot, give Copilot's full model names, e.g. MODEL=claude-sonnet-4.5, and AUDIT_MODEL too (it defaults to 'opus') — run copilot, then /model, to list them. Stopping."; exit 1 ;; esac
    done ;;
  *) echo "AGENT must be claude or copilot — stopping."; exit 1 ;;
esac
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
QUIET="${QUIET:-}"
LOGS=review/logs
ONLY="${ONLY:-}"                       # run just this skill per note, with its own done-list
case "$ONLY" in fix-note) echo "fix-note needs a blind report: run ONLY=audit-note, which runs the fix after the audit — stopping."; exit 1 ;; esac
# The done-list is tracked in git (docs/), so every collaborator's machine knows what is finished.
DONE=docs/queue-done.txt; [ -z "$ONLY" ] || DONE="docs/queue-done.$ONLY.txt"
AUDITED=docs/queue-done.audit-note.txt # notes that passed the blind audit — written by full runs too
HELD=docs/queue-held.txt               # "<note> TAB <date> TAB <reason>": a major finding survived the re-audit
AUDITLOG=docs/audit-log.tsv            # one row per blind audit
DEFERRED=docs/deferred.md              # points a session could not settle: the cautious reading taken, one line each
STATE=review/in-progress.txt           # "<step> TAB <HEAD when the step began> TAB <note>" while a step runs
RESUME=review/resume.txt               # "<note> TAB <stage>": where recover() says an interrupted audit resumes
mkdir -p "$LOGS" docs; touch "$DONE" review/rewritten.txt review/verified.txt
OLD_DONE=review/done.txt; [ -z "$ONLY" ] || OLD_DONE="review/done.$ONLY.txt"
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

[ "$(git branch --show-current)" = "drafts" ] || { echo "Not on the drafts branch — stopping."; exit 1; }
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
less() { awk -v a="$1" -v b="$2" 'BEGIN { exit !(a + 0 < b + 0) }'; }   # less <a> <b>
spent_line() {
  local who="API"; [ "$BILLING" = api ] || who="subscription, at API rates"
  if [ -n "$BUDGET" ]; then echo "spent \$$(spent) of \$$BUDGET this month ($who)"; else echo "spent \$$(spent) this month ($who; no BUDGET set)"; fi
}
record_spend() {   # record_spend <note> <step label> <model> <event stream> — add the session's row; print "<billing> <subtype>"
  [ -s "$SPEND" ] || printf 'timestamp\tnote\tstep\tmodel\tbilling\tcost_usd\toutcome\n' > "$SPEND"
  python3 - "$SPEND" "$(date '+%F %H:%M')" "$@" << 'PY'
import json, sys
spend, when, note, label, model, stream = sys.argv[1:7]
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
sub = "-"
if res is not None:                                   # a row for every session that ended, failed ones too
    sub = "_".join(str(res.get("subtype") or "-").split())
    if res.get("is_error") and "budget" not in sub.lower() and "max budget" in str(res.get("result") or "").lower(): sub += "_budget"
    cost = res.get("total_cost_usd")
    cost = cost if isinstance(cost, (int, float)) else 0
    outcome = "ok" if sub == "success" and not res.get("is_error") else ("error" if sub == "success" else sub)
    with open(spend, "a", encoding="utf-8") as f:
        f.write("\t".join([when, note, label, model, billing, "{:.4f}".format(cost), outcome]) + "\n")
print(billing, sub)
PY
}

# Live progress: turn Claude Code's event stream into one short line per action.
progress() {
  python3 -u -c '
import json, sys, time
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
        money = ", ${:.2f} at API rates".format(cost) if isinstance(cost, (int, float)) else ""
        print("      {}  finished: {} turns{}{}".format(clock(), turns, money, " — ERROR" if ev.get("is_error") else ""), flush=True)
        if ev.get("is_error"):
            print("      " + short(final, 400), flush=True)
print("\n" + final + "\n")
'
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
             "Read(./review/*.verify.*.md)" "Read(./review/*.fixes.1.md)" "Read(./review/*.sahihayn.md)")
PACKET_ARGS=()   # set by a caller for one step: extra arguments for audit.py --packet (--part K/N, --lean)
STEP_EXTRA=""    # set by a caller for one step: a sentence added to the prompt

step() {   # step <skill> <note> [<log label>]
  local log="$LOGS/$2.${3:-$1}.log" prompt="Follow .claude/skills/$1/SKILL.md for the note: $2" model="$MODEL"
  local extra=() cap=() rem rc seen
  if [ -n "$BUDGET" ]; then
    rem=$(left)
    if less "$rem" "$STEP_MIN"; then   # the state file stays, so the next run resumes at this step
      echo "    budget reached: $(spent_line) — stopping before this step. Run the same command again with more budget to resume here."
      exit 0
    fi
    cap=(--max-budget-usd "$(awk -v r="$rem" -v c="$STEP_CAP" 'BEGIN { printf "%.2f", (r < c) ? r : c }')")
  fi
  case "$1" in
    ledger) model="$LEDGER_MODEL" ;; rewrite-note) model="$REWRITE_MODEL" ;; verify-note) model="$VERIFY_MODEL" ;;
    audit-note) model="$AUDIT_MODEL" ;; fix-note) model="$FIX_MODEL" ;; restyle-note) model="$RESTYLE_MODEL" ;;
  esac
  if [ "$1" = audit-note ]; then
    # No packet: it holds the ledgers, and the blind audit is the reading that must not see them.
    rm -f "review/$2.packet.md"
    prompt="$prompt — BLIND: read only the note and the pages its footnotes cite. Do not open ledger/, docs/deferred.md, review/$2.packet.md, or any other file in review/ about this note (verify report, earlier blind report, fixes, logs), and do not run audit.py --packet, --sheet or --note. Write your report to review/$2.blind.md; its first line must be the TALLY line."
    [ "$AGENT" = copilot ] || extra=("${BLIND_FLAGS[@]}")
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
  claude -p "$prompt" --model "$model" "${CLAUDE_FLAGS[@]}" ${extra[@]+"${extra[@]}"} ${cap[@]+"${cap[@]}"} \
      --output-format stream-json --verbose < /dev/null 2> "$log.err" \
    | tee "$log.jsonl" | progress | tee "$log" | if [ -n "$QUIET" ]; then cat > /dev/null; else grep -E '^      '; fi
  rc="${PIPESTATUS[0]}"
  stray_writes "$log"
  seen="$(record_spend "$2" "${3:-$1}" "$model" "$log.jsonl")"
  case "$seen" in *[Bb]udget*)
    echo "    this step was stopped by its spending cap (--max-budget-usd ${cap[1]:-}) — it counts as a failed step."
    [ "$rc" -ne 0 ] || rc=1 ;;
  esac
  case "$BILLING $seen" in
    "api subscription "*) echo "  ✗ this session was billed to the subscription, not the API key — stopping. (Recorded in $SPEND.)"; exit 1 ;;
    "subscription api "*) echo "  ✗ this session was billed to an API key, not the subscription — stopping. (Recorded in $SPEND.)"; exit 1 ;;
  esac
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
  # Sessions leave names unlinked; link_notes.py links the first mention of each, free of charge. It runs after
  # the rewrite, so the verify reads the links, and after every later step, always behind that step's guard.
  if [ "$2" != ledger ]; then python3 link_notes.py "$1" | head -n 1 | sed 's/^/    /' || echo "    ! link_notes.py failed — run it by hand: python3 link_notes.py \"$1\""; fi
  git add -A -- ledger && git add -u -- ':(glob)*.md' || return 1
  git add -- link_names.json || return 1                       # a verify may add a name to its "skip" list
  [ ! -f "$DEFERRED" ] || git add -- "$DEFERRED" || return 1   # lines the session appended to the deferred log
  [ $# -le 2 ] || git add -- "${@:3}" || return 1
  if git diff --cached --quiet; then echo "    ($2 changed nothing)"; return 0; fi
  echo "    changed: $(git diff --cached --name-only | sed 's/\.md$//' | paste -sd ',' - | sed 's/,/, /g')"
  gitc commit -q -m "vault backup: $2 $1" || return 1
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
links = lambda t: {x.strip() for x in re.findall(r"\[\[([^\]|#]+)", t)}
year = lambda t: re.fullmatch(r"\d+-ah", t) is not None
bad = []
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
added = links(new) - links(old)
if added: bad.append("new link targets: " + ", ".join(sorted(added)))
if bad:
    print("    the fix changed what it must defer: " + "; ".join(bad)); sys.exit(1)
PY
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
  [ ! -s "$rp" ] || return 0
  miss="$(python3 audit.py --sahihayn "$n" 2> /dev/null | tail -n 1)"
  case "$miss" in MISSING\ none|"") return 0 ;; MISSING\ *) miss="${miss#MISSING }" ;; *) return 0 ;; esac
  echo "  ── 0/6 ledger — Ṣaḥīḥayn reports the chapter names ($(echo "$miss" | grep -o '[0-9]\+' | wc -l | tr -d ' ') numbers in the editors' notes)"
  begin ledger-sahihayn "$n"
  STEP_EXTRA="ṢAḤĪḤAYN PASS (see the skill): the chapter is already ledgered — do not re-read it and do not edit those ledgers. The editors' notes of its pages give these ḥadīth numbers: $miss. Ledger the reports among them that tell this note's subject in one new ledger file, and write review/$n.sahihayn.md with one line per number."
  PACKET_ARGS=(--lean)
  step ledger "$n" ledger-sahihayn || { echo "  ✗ the Ṣaḥīḥayn pass failed — see $LOGS/$n.ledger-sahihayn.log"; exit 1; }
  STEP_EXTRA=""; PACKET_ARGS=()
  [ -s "$rp" ] || { echo "  ✗ the Ṣaḥīḥayn pass wrote no $rp — see $LOGS/$n.ledger-sahihayn.log"; exit 1; }
  python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
  echo "    $(grep -c -i 'ledgered' "$rp" || true) report(s) ledgered of $(grep -c . "$rp") looked at"
  commit_step "$n" ledger || { echo "  ✗ commit failed after the Ṣaḥīḥayn pass"; exit 1; }
}

# ── Verify: a long note in parts, so that every section is read against its entries.
verify_note() {   # verify_note <note>
  local n="$1" pf="review/$1.verify.parts" np k
  if [ -s "$pf" ] && [ -s "review/$n.parts.json" ]; then np="$(head -n 1 "$pf")"; np="${np#N }"   # an interrupted run's split stands
  else np="$(python3 audit.py --packet "$n" --parts 2> /dev/null | awk '/^PARTS /{print $2}')"; fi
  case "$np" in ''|*[!0-9]*) np=1 ;; esac
  if [ "$np" -le 1 ]; then
    rm -f "$pf" "review/$n.parts.json"
    begin verify-note "$n"
    step verify-note "$n" || { echo "  ✗ verify failed — see $LOGS/$n.verify-note.log"; exit 1; }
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
    git checkout -q -- "$n.md" && echo "    restyle discarded: the note is back as verify left it (see $LOGS/$n.restyle-note.log)"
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
    reaudit) echo "    resuming at the re-audit" ;;
    fix2)
      if read_tally "$r" > /dev/null && [ -f "$r1" ]; then echo "    resuming at the fix of the re-audit's findings, with its report already written"
      else echo "    (the re-audit's report is missing or unreadable — re-auditing)"; from=reaudit; fi ;;
    after-fix2) echo "    the re-audit's findings were already fixed and committed"; return 0 ;;
    "") ;;
    *) echo "    (unknown resume stage '$from' — auditing afresh)"; from="" ;;
  esac
  if [ "$from" != reaudit ] && [ "$from" != fix2 ]; then
    if [ -z "$from" ]; then
      echo "  ── $L_AUDIT blind audit"
      rm -f "$r" "$r1" "$fx"           # nothing from an earlier run may sit beside the auditor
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
      begin fix-note "$n"
      rm -f "$fx"
      step fix-note "$n" || { echo "  ✗ fix failed — see $LOGS/$n.fix-note.log"; exit 1; }
      read_fixes "$fx" || { echo "  ✗ fix wrote no valid report — see $LOGS/$n.fix-note.log"; exit 1; }
      guard_fix "$n" || { echo "  ✗ see $fx and $LOGS/$n.fix-note.log; the edits stay uncommitted — stopping."; exit 1; }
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
    begin fix-note-2 "$n"
    if [ ! -f "$fx1" ] && [ -f "$fx" ]; then mv "$fx" "$fx1"; fi   # keep the first fixes report
    rm -f "$fx"
    step fix-note "$n" fix-note-2 || { echo "  ✗ fix failed — see $LOGS/$n.fix-note-2.log"; exit 1; }
    read_fixes "$fx" || { echo "  ✗ fix wrote no valid report — see $LOGS/$n.fix-note-2.log"; exit 1; }
    guard_fix "$n" || { echo "  ✗ see $fx and $LOGS/$n.fix-note-2.log; the edits stay uncommitted — stopping."; exit 1; }
    echo "    fix: $F_APPLIED applied, $F_REJECTED rejected, $F_DEFERRED deferred"
    log_row "$n" 2 "$T_CLAIMS" 0 "$T_MINOR" "$F_APPLIED" "$F_REJECTED" "$F_DEFERRED" "passed, fixed"
    commit_step "$n" fix "$AUDITLOG" || { echo "  ✗ commit failed after the fix"; exit 1; }
  fi
}

recover() {   # tidy up after a run that was interrupted or failed mid-step
  local l st head nt stage=""
  for l in .git/index.lock .git/HEAD.lock; do
    if [ -e "$l" ] && ! pgrep -x git > /dev/null 2>&1; then
      rm -f "$l" && echo "Removed a stale $l left by an interrupted run."
    fi
  done
  [ -f "$STATE" ] || return 0
  IFS=$'\t' read -r st head nt < "$STATE" || true
  echo "The last run stopped during '$st' of: $nt"
  # The deferred log goes aside with the note when it is tracked (the redone step writes its lines again);
  # an untracked one is left where it is, so that stashing never removes the file.
  local paths=("$nt.md" ledger)
  git ls-files --error-unmatch -- "$DEFERRED" > /dev/null 2>&1 && paths+=("$DEFERRED")
  if [ -n "$(git status --porcelain -- "${paths[@]}")" ]; then
    if git stash push --include-untracked -m "interrupted $st: $nt ($(date '+%F %H:%M'))" -- "${paths[@]}" > /dev/null; then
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
      if [ -n "$(git log --oneline "$head..HEAD" -- "$nt.md" 2> /dev/null)" ]; then
        grep -qxF -- "$nt" review/rewritten.txt || echo "$nt" >> review/rewritten.txt
        echo "  Its rewrite had already been committed, so it resumes at verify."
      fi ;;
    verify-note)
      if [ -z "$ONLY" ] && [ -n "$(git log --oneline "$head..HEAD" -- "$nt.md" ledger 2> /dev/null)" ]; then
        grep -qxF -- "$nt" review/verified.txt || echo "$nt" >> review/verified.txt
        echo "  Its verify had already been committed, so it resumes at the blind audit."
      fi ;;
    fix-note)
      if [ -n "$(git log --oneline "$head..HEAD" -- "$nt.md" ledger "$AUDITLOG" 2> /dev/null)" ]; then
        stage=after-fix; echo "  Its fix had already been committed, so it resumes after the fix."
      else
        stage=fix; echo "  It resumes at the fix, from the blind report already written."
      fi ;;
    ledger)
      # A part whose ledger was committed but not yet recorded: record it, so the next part starts after it.
      if [ -n "$(git log --oneline "$head..HEAD" -- ledger 2> /dev/null)" ] && [ -s "review/$nt.ledger-next.txt" ]; then
        l="$(head -n 1 "review/$nt.ledger-next.txt")"; l="${l%$'\r'}"
        if [[ $l =~ ^(DONE|NEXT\ [SIB]\ [0-9]+:[0-9]+)$ ]] && [ "$l" != "$(ledger_state "$nt")" ]; then
          echo "$l" >> "review/$nt.ledger-state.txt"; echo "  Its last ledger part had already been committed ($l)."
        fi
      else
        echo "  The ledger resumes at the part that was interrupted."
      fi ;;
    ledger-sahihayn)
      [ -n "$(git log --oneline "$head..HEAD" -- ledger 2> /dev/null)" ] || rm -f "review/$nt.sahihayn.md"
      echo "  The Ṣaḥīḥayn pass is done again if it had not been committed." ;;
    verify-part) echo "  The verify resumes at the part that was interrupted." ;;
    restyle-note)
      if [ -n "$(git log --oneline "$head..HEAD" -- "$nt.md" 2> /dev/null)" ]; then
        grep -qxF -- "$nt" review/restyled.txt 2> /dev/null || echo "$nt" >> review/restyled.txt
        echo "  Its restyle had already been committed, so it resumes at the blind audit."
      else
        echo "  The restyle is done again."
      fi ;;
    audit-note-2) stage=reaudit; echo "  It resumes at the re-audit." ;;
    fix-note-2)
      if [ -n "$(git log --oneline "$head..HEAD" -- "$nt.md" ledger "$AUDITLOG" 2> /dev/null)" ]; then
        stage=after-fix2; echo "  The fix of its re-audit's findings had already been committed, so it resumes at the checks."
      else
        stage=fix2; echo "  It resumes at the fix of the re-audit's findings, from the report already written."
      fi ;;
    audit-note) echo "  The blind audit starts again from the beginning." ;;
  esac
  [ -z "$stage" ] || set_resume "$nt" "$stage"
  rm -f "$STATE"
}
begin() { printf '%s\t%s\t%s\n' "$1" "$(git rev-parse HEAD)" "$2" > "$STATE"; }   # begin <step> <note>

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
echo "Models: ledger $LEDGER_MODEL, rewrite $REWRITE_MODEL, verify $VERIFY_MODEL, restyle $RESTYLE_MODEL, blind audit $AUDIT_MODEL, fix $FIX_MODEL."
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
else echo "Each note: ledger (only if its own is missing) (in parts if the chapter is long; then its Ṣaḥīḥayn reports) → rewrite → verify (in parts if the note is long) → restyle (if its prose is heavy) → blind audit → fix → re-audit → fix of its minors (fresh session each, the last three only if needed) → checks."; fi
[ "$held" -eq 0 ] || echo "Held notes are skipped until their line is deleted from $HELD."
[ -n "$QUIET" ] || echo "Lines below are the session's actions as they happen; full reports go to $LOGS/."

i=0; nheld=0; started=$(date +%s)
while IFS= read -r line || [ -n "$line" ]; do
  note="$(trim "$line")"
  case "$note" in ""|\#*) continue ;; esac
  grep -qxF -- "$note" "$DONE" && continue
  is_held "$note" && continue
  if [ "$LIMIT" -gt 0 ] && [ "$i" -ge "$LIMIT" ]; then echo; echo "Reached LIMIT=$LIMIT — stopping here."; break; fi
  if [ -n "$BUDGET" ] && less "$(left)" "$NOTE_RESERVE"; then
    echo; echo "Budget: $(spent_line) — less than \$$NOTE_RESERVE left, so no further note is started."; break
  fi
  i=$((i + 1))
  [ -f "$note.md" ] || { echo "No such note: '$note' — stopping. (Names are the file names without .md.)"; exit 1; }
  echo
  echo "══ [$i/$todo] $note   $(date '+%H:%M')"
  before=$(git rev-parse --short HEAD)
  RESULT=passed; HELD_WHY=""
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
        sahihayn_pass "$note"
        echo "  ── 1/6 rewrite"
        begin rewrite-note "$note"
        step rewrite-note "$note" || { echo "  ✗ rewrite failed — see $LOGS/$note.rewrite-note.log"; exit 1; }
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
    if [ -z "$ONLY" ]; then echo "$note" >> "$AUDITED"; record+=("$AUDITED"); fi
  fi
  if [ -z "$ONLY" ] || [ "$ONLY" = audit-note ]; then record+=("$AUDITLOG"); fi
  rm -f "$STATE"
  # Record it in git with the note's last commit, so a collaborator who pulls skips it too.
  verb=done; [ "$RESULT" = held ] && verb=held
  git add -- "${record[@]}" && gitc commit -q -m "vault backup: $verb $note" \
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
echo "Queue finished: $i notes in $mins min ($nheld held — see $HELD). Reports: review/<note>.verify.md, .blind.md, .fixes.md. Nothing pushed — run: git push origin drafts"
if [ "$BILLING" = api ] || [ -n "$BUDGET" ]; then echo "$(spent_line) — details: ./rewrite-queue.sh --spend"; fi
