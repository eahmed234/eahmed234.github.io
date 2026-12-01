#!/usr/bin/env bash
# Rewrite, verify and blind-audit a list of notes with Claude Code (or GitHub Copilot CLI), one fresh
# session per step.
#
#   ./rewrite-queue.sh                 # reads review/queue.txt — one note name per line, # for comments
#   MODEL=opus ./rewrite-queue.sh big.txt
#   QUIET=1 ./rewrite-queue.sh         # one line per step instead of live progress
#   LIMIT=10 ./rewrite-queue.sh docs/rewrite-order.txt   # the next ten notes of the full list
#   AUDIT_MODEL=opus FIX_MODEL=sonnet ./rewrite-queue.sh  # models for the blind audit and its fix
#                                      # (per-step: LEDGER_MODEL REWRITE_MODEL VERIFY_MODEL AUDIT_MODEL FIX_MODEL)
#   python3 audit.py --voice > review/restyle.txt && ONLY=restyle-note ./rewrite-queue.sh review/restyle.txt
#                                      # run one skill only (here: the wording pass) over a list
#   ONLY=audit-note ./rewrite-queue.sh docs/queue-done.txt
#                                      # bring notes finished before the blind audit existed up to standard:
#                                      # blind audit → fix → re-audit if there was a major finding
#   AGENT=copilot MODEL=<copilot model name> AUDIT_MODEL=<copilot model name> ./rewrite-queue.sh
#                                      # run the steps with Copilot CLI instead
#                                      # (see docs/collaborating.md; `copilot` then /model lists the names)
#
# Each note: ledger (only if its own is missing) → rewrite → verify → blind audit (audit-note: reads the
# note against its pages without the ledgers) → fix (fix-note, only if the audit found anything) →
# re-audit (only if the first audit found a MAJOR error) → the mechanical checks of audit.py.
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
QUEUE="${1:-review/queue.txt}"
MODEL="${MODEL:-sonnet}"
REWRITE_MODEL="${REWRITE_MODEL:-$MODEL}"   # per-step models, e.g. REWRITE_MODEL=haiku VERIFY_MODEL=sonnet
VERIFY_MODEL="${VERIFY_MODEL:-$MODEL}"
LEDGER_MODEL="${LEDGER_MODEL:-$REWRITE_MODEL}"  # the note's own ledger, built first in a session of its own if missing
AUDIT_MODEL="${AUDIT_MODEL:-opus}"     # the blind audit: the reading that must catch what the others missed
FIX_MODEL="${FIX_MODEL:-$AUDIT_MODEL}" # applies the blind report
EFFORT="${EFFORT:-}"                   # EFFORT=medium ./rewrite-queue.sh — passed to claude --effort if set
AGENT="${AGENT:-claude}"               # claude | copilot
case "$AGENT" in
  claude) command -v claude > /dev/null || { echo "Claude Code (claude) is not installed — stopping."; exit 1; } ;;
  copilot)
    command -v copilot > /dev/null || { echo "GitHub Copilot CLI (copilot) is not installed — see docs/collaborating.md."; exit 1; }
    for m in "$LEDGER_MODEL" "$REWRITE_MODEL" "$VERIFY_MODEL" "$AUDIT_MODEL" "$FIX_MODEL"; do
      case "$m" in sonnet|opus|haiku) echo "With AGENT=copilot, give Copilot's full model names, e.g. MODEL=claude-sonnet-4.5, and AUDIT_MODEL too (it defaults to 'opus') — run copilot, then /model, to list them. Stopping."; exit 1 ;; esac
    done ;;
  *) echo "AGENT must be claude or copilot — stopping."; exit 1 ;;
esac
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
             "Read(./review/*.blind.1.md)" "Read(./review/logs/**)" "Read(./docs/deferred.md)")

step() {   # step <skill> <note> [<log label>]
  local log="$LOGS/$2.${3:-$1}.log" prompt="Follow .claude/skills/$1/SKILL.md for the note: $2" model="$MODEL"
  local extra=()
  case "$1" in
    ledger) model="$LEDGER_MODEL" ;; rewrite-note) model="$REWRITE_MODEL" ;; verify-note) model="$VERIFY_MODEL" ;;
    audit-note) model="$AUDIT_MODEL" ;; fix-note) model="$FIX_MODEL" ;;
  esac
  if [ "$1" = audit-note ]; then
    # No packet: it holds the ledgers, and the blind audit is the reading that must not see them.
    rm -f "review/$2.packet.md"
    prompt="$prompt — BLIND: read only the note and the pages its footnotes cite. Do not open ledger/, docs/deferred.md, review/$2.packet.md, or any other file in review/ about this note (verify report, earlier blind report, fixes, logs), and do not run audit.py --packet, --sheet or --note. Write your report to review/$2.blind.md; its first line must be the TALLY line."
    [ "$AGENT" = copilot ] || extra=("${BLIND_FLAGS[@]}")
  # Build the packet now, so the session starts by reading one file instead of searching for things.
  elif python3 audit.py --packet "$2" > /dev/null 2>&1; then
    prompt="$prompt — its packet is already at review/$2.packet.md (read it; no need to regenerate it first)."
  fi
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
  if [ -n "$QUIET" ]; then
    claude -p "$prompt" --model "$model" "${CLAUDE_FLAGS[@]}" ${extra[@]+"${extra[@]}"} < /dev/null > "$log" 2>&1
  else
    claude -p "$prompt" --model "$model" "${CLAUDE_FLAGS[@]}" ${extra[@]+"${extra[@]}"} \
        --output-format stream-json --verbose < /dev/null 2> "$log.err" \
      | tee "$log.jsonl" | progress | tee "$log" | grep -E '^      '
    return "${PIPESTATUS[0]}"
  fi
}

LIMIT="${LIMIT:-0}"     # LIMIT=10 ./rewrite-queue.sh list.txt  → stop after ten notes

commit_step() {   # commit_step <note> <what> [<extra path>…] — commit what the session changed: notes in the root, ledgers
  git add -A -- ledger && git add -u -- ':(glob)*.md' || return 1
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

# audit_cycle <note> [<resume stage>] — blind audit → fix (if any finding) → re-audit (if any major).
# Sets RESULT to passed or held, and HELD_WHY. Exits the script on a failed step.
audit_cycle() {
  local n="$1" from="${2:-}" r="review/$1.blind.md" r1="review/$1.blind.1.md" fx="review/$1.fixes.md"
  local c1=0 M1=1 m1=0 outcome snap
  RESULT=passed; HELD_WHY=""
  case "$from" in
    fix|after-fix)
      if ! read_tally "$r" > /dev/null; then echo "    (the earlier blind report is missing or unreadable — auditing afresh)"; from=""
      elif [ "$from" = fix ]; then echo "    resuming at the fix, with the blind report already written"
      else echo "    resuming after the fix, which is already committed"; fi ;;
    reaudit) echo "    resuming at the re-audit" ;;
    "") ;;
    *) echo "    (unknown resume stage '$from' — auditing afresh)"; from="" ;;
  esac
  if [ "$from" != reaudit ]; then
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
  echo "  ── $L_REAUDIT re-audit (fresh session, blind again)"
  begin audit-note-2 "$n"
  if [ ! -f "$r1" ] && [ -f "$r" ]; then mv "$r" "$r1"; fi   # keep the first report, out of the auditor's way
  rm -f "$r"
  snap="$(snapshot "$n")"
  step audit-note "$n" audit-note-2 || { echo "  ✗ re-audit failed — see $LOGS/$n.audit-note-2.log"; exit 1; }
  [ "$(snapshot "$n")" = "$snap" ] || { echo "  ✗ the re-audit changed the note or a ledger, which it must never do — stopping."; exit 1; }
  read_tally "$r" || { echo "  ✗ re-audit wrote no valid report — see $LOGS/$n.audit-note-2.log"; exit 1; }
  echo "    re-audit: $T_CLAIMS claims checked, $T_MAJOR major, $T_MINOR minor"
  if [ "$T_MAJOR" -gt 0 ]; then
    RESULT=held
    HELD_WHY="$T_MAJOR major after the re-audit: $(grep -E '^### [0-9]+\. .*MAJOR' "$r" | sed -E 's/^### [0-9]+\. //' | paste -sd ';' - | sed 's/;/; /g') (review/$n.blind.md, .blind.1.md, .fixes.md)"
    log_row "$n" 2 "$T_CLAIMS" "$T_MAJOR" "$T_MINOR" - - - held
  else
    log_row "$n" 2 "$T_CLAIMS" "$T_MAJOR" "$T_MINOR" - - - passed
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
    audit-note-2) stage=reaudit; echo "  It resumes at the re-audit." ;;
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
echo "Models: ledger $LEDGER_MODEL, rewrite $REWRITE_MODEL, verify $VERIFY_MODEL, blind audit $AUDIT_MODEL, fix $FIX_MODEL."
echo "Commits as: $GIT_NAME <$GIT_EMAIL>"
if [ "$ONLY" = audit-note ]; then echo "Each note: blind audit → fix (if it found anything) → re-audit (if it found a major error) → checks. (Done-list: $DONE)"
elif [ -n "$ONLY" ]; then echo "Each note: $ONLY only, then checks. (Done-list: $DONE)"
else echo "Each note: ledger (only if its own is missing) → rewrite → verify → blind audit → fix → re-audit (fresh session each, the last two only if needed) → checks."; fi
[ "$held" -eq 0 ] || echo "Held notes are skipped until their line is deleted from $HELD."
[ -n "$QUIET" ] || echo "Lines below are the session's actions as they happen; full reports go to $LOGS/."

i=0; nheld=0; started=$(date +%s)
while IFS= read -r line || [ -n "$line" ]; do
  note="$(trim "$line")"
  case "$note" in ""|\#*) continue ;; esac
  grep -qxF -- "$note" "$DONE" && continue
  is_held "$note" && continue
  if [ "$LIMIT" -gt 0 ] && [ "$i" -ge "$LIMIT" ]; then echo; echo "Reached LIMIT=$LIMIT — stopping here."; break; fi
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
    else
      if grep -qxF -- "$note" review/rewritten.txt; then
        echo "  ── 1/6 rewrite — already committed in an earlier run; resuming at verify"
      else
        # The note's own ledger, if it has none, in a session of its own (it may run on a cheaper model).
        if python3 audit.py --packet "$note" > /dev/null 2>&1 && grep -q '\*\*Own ledgers:\*\* none' "review/$note.packet.md"; then
          echo "  ── 0/6 ledger"
          begin ledger "$note"
          step ledger "$note" || { echo "  ✗ ledger failed — see $LOGS/$note.ledger.log"; exit 1; }
          python3 audit.py --ledger > /dev/null || { echo "  ✗ ledger snippets are not verbatim on their pages — stopping. Run: python3 audit.py --ledger"; exit 1; }
          commit_step "$note" ledger || { echo "  ✗ commit failed after the ledger"; exit 1; }
        fi
        echo "  ── 1/6 rewrite"
        begin rewrite-note "$note"
        step rewrite-note "$note" || { echo "  ✗ rewrite failed — see $LOGS/$note.rewrite-note.log"; exit 1; }
        commit_step "$note" rewrite || { echo "  ✗ commit failed after the rewrite"; exit 1; }
        echo "$note" >> review/rewritten.txt
      fi
      echo "  ── 2/6 verify"
      begin verify-note "$note"
      step verify-note  "$note" || { echo "  ✗ verify failed — see $LOGS/$note.verify-note.log"; exit 1; }
      commit_step "$note" verify || { echo "  ✗ commit failed after the verify"; exit 1; }
      echo "$note" >> review/verified.txt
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
done < "$QUEUE"

mins=$(( ($(date +%s) - started) / 60 ))
echo
echo "Queue finished: $i notes in $mins min ($nheld held — see $HELD). Reports: review/<note>.verify.md, .blind.md, .fixes.md. Nothing pushed — run: git push origin drafts"
