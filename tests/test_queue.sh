#!/usr/bin/env bash
# Tests for rewrite-queue.sh: the queue's state machine, with a stub `claude` and a stub audit.py in a
# throwaway repository per case. No network, no model, nothing outside a temporary folder. JOBS=1, but for one case.
#   bash tests/test_queue.sh                               # this checkout's script
#   QUEUE_SCRIPT=/path/to/old.sh bash tests/test_queue.sh  # another one
#   bash tests/test_queue.sh limit restyle                 # only the cases whose names contain these words
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="${QUEUE_SCRIPT:-$ROOT/rewrite-queue.sh}"
TMP="$(mktemp -d)" || exit 1
trap 'rm -rf "$TMP"' EXIT
trap 'exit 130' INT TERM
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset ANTHROPIC_API_KEY BILLING BUDGET AGENT ONLY REDO EFFORT MODEL QUEUE_WORKER QUEUE_SPEND COMMIT_NAME COMMIT_EMAIL
unset MAX_WAIT LIMIT_GRACE LIMIT_BEAT LIMIT FIX_RESUME FIX_CHECK RESTYLE SAHIHAYN COVERAGE

mkdir -p "$TMP/bin"
# The stub session. $HOOK/hook, if a case writes one, runs first with the skill's name: it may act in the
# repository and, by exiting 10, stand in for the whole session (exit 1: the session fails).
cat > "$TMP/bin/claude" << 'STUB'
#!/usr/bin/env bash
skill="${2#Follow .claude/skills/}"; skill="${skill%%/*}"
echo "$skill" >> "$HOOK/calls"
ok() { echo '{"type":"result","subtype":"success","is_error":false,"total_cost_usd":0.1,"session_id":"00000000-0000-0000-0000-000000000000"}'; }
if [ -f "$HOOK/hook" ]; then
  bash "$HOOK/hook" "$skill"; rc=$?
  [ "$rc" -ne 10 ] || exit 0
  [ "$rc" -eq 0 ] || exit "$rc"
fi
case "$skill" in
  rewrite-note) echo rewritten >> N.md ;;
  verify-note) echo "Supported: 1" > review/N.verify.md ;;
  restyle-note) echo "A plainer sentence." >> N.md ;;
  audit-note)
    if [ -f "$HOOK/minor" ] && [ ! -f "$HOOK/audited" ]; then
      printf 'TALLY claims=3 major=0 minor=1\nPAGES READ: x\n### 1. MINOR x\n' > review/N.blind.md; touch "$HOOK/audited"
    else printf 'TALLY claims=3 major=0 minor=0\nPAGES READ: x\n' > review/N.blind.md; fi ;;
  fix-note) echo "The fixed sentence." >> N.md; printf 'FIXES applied=1 rejected=0 deferred=0\n1. APPLIED x\n' > review/N.fixes.md ;;
  check-fix) printf 'CHECK problems=0 repaired=0\n' > review/N.check.md ;;
esac
ok
STUB
chmod +x "$TMP/bin/claude"

setup() {   # setup — a new repository with two notes; leaves us in it
  R="$(mktemp -d "$TMP/case.XXXXXX")"; export HOOK="$R/hook" QUEUE_WORK="$R/work"
  mkdir -p "$HOOK" "$R/repo"; cd "$R/repo" || exit 1
  cp "$SCRIPT" rewrite-queue.sh; cp "$ROOT/fix_check.py" "$ROOT/queue_merge.py" .
  cat > audit.py << 'PY'
import os, sys
if "--readability" in sys.argv: print("RESTYLE yes" if os.path.exists(os.environ["HOOK"] + "/restyle") else "RESTYLE no")
PY
  : > link_notes.py; echo '{}' > link_names.json
  mkdir ledger review docs; echo entry > ledger/a.md
  printf '# N\n\nThe old sentence.\n' > N.md; printf '# Other\n' > Other.md; printf '# Staged\n' > Staged.md
  for f in queue-done.txt queue-done.audit-note.txt; do echo '# list' > "docs/$f"; done
  printf 'date\tnote\n' > docs/audit-log.tsv; echo '# deferred' > docs/deferred.md
  echo 'review/' > .gitignore; echo N > review/queue.txt
  git init -q -b drafts; git config user.name Test; git config user.email test@example.invalid
  git add -A; git commit -qm start
}
hook() { cat > "$HOOK/hook"; }
run() { OUT="$(PATH="$TMP/bin:$PATH" JOBS=1 QUIET=1 timeout 30 bash ./rewrite-queue.sh 2>&1)"; RC=$?; }
calls() { [ -f "$HOOK/calls" ] || { echo 0; return; }; grep -cx -- "$1" "$HOOK/calls" || true; }
done_n() { grep -qx N docs/queue-done.txt; }
committed_in() { git log --format=%H "$@" | head -n 1 | grep -q .; }   # committed_in [<log options>] -- <path>
says() { grep -q -- "$1" <<< "$OUT"; }
fail() { WHY="$1"; return 1; }

test_normal_note() {
  setup; run
  [ "$RC" = 0 ] || fail "exit $RC" || return
  done_n || fail "not marked done" || return
  [ -z "$(git status --porcelain)" ] || fail "left the tree dirty" || return
  git log --format=%s | grep -qx 'vault backup: rewrite N' || fail "no rewrite commit"
}
test_unrelated_and_staged_edits() {
  setup
  hook << 'H'
[ "$1" != rewrite-note ] || { echo "owner's draft" >> Other.md; echo "owner's staged work" >> Staged.md; git add Staged.md; echo "owner's ledger edit" > ledger/own.md; }
H
  echo "edited before the run" >> docs/deferred.md
  run
  done_n || fail "not marked done" || return
  [ "$(git log --format=%s -- Other.md Staged.md docs/deferred.md)" = start ] || fail "an owner's edit was committed" || return
  git diff --cached --name-only | grep -qx Staged.md || fail "the staged file is no longer staged" || return
  says 'left uncommitted.*Other.md' || fail "the unrelated note was not named" || return
  says 'edited before the step began.*docs/deferred.md' || fail "the earlier edit was not named"
}
test_session_edits_to_another_note() {   # the session's log names the hub; nobody's log names Other.md
  setup; echo '# Hub' > 'The Sīrah.md'; git add -A; git commit -qm hub
  hook << 'H'
[ "$1" = rewrite-note ] || exit 0
echo "line for N" >> 'The Sīrah.md'; echo "owner's draft" >> Other.md
printf '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t","name":"Edit","input":{"file_path":"%s/The Sīrah.md"}}]}}\n' "$PWD"
H
  run
  done_n || fail "not marked done" || return
  git show 'HEAD:The Sīrah.md' | grep -q 'line for N' || fail "the session's own edit was left out" || return
  [ "$(git log --format=%s -- Other.md)" = start ] || fail "the owner's edit was committed" || return
  ! says 'left uncommitted.*Sīrah' || fail "the hub was named as left out"
}
test_dirty_note_is_skipped() {
  setup; echo "owner's edit" >> N.md; run
  [ "$(calls rewrite-note)" = 0 ] || fail "a session ran on it" || return
  says 'skipped: N.md' || fail "no message" || return
  grep -q "owner's edit" N.md || fail "the edit is gone"
}
test_wrong_branch_mid_run() {
  setup; git branch main
  hook << 'H'
[ "$1" != rewrite-note ] || git checkout -q main
H
  run
  [ "$RC" != 0 ] || fail "exit 0" || return
  [ "$(git log --format=%s main)" = start ] || fail "something was committed on main" || return
  says "now on 'main'" || fail "no message"
}
test_noop_rewrite() {
  setup
  hook << 'H'
[ "$1" != rewrite-note ] || { echo '{"type":"result","subtype":"success","is_error":false}'; exit 10; }
H
  run
  [ "$RC" != 0 ] && ! done_n || fail "a note nobody rewrote passed"
}
test_missing_verify_report() {
  setup; echo stale > review/N.verify.md
  hook << 'H'
[ "$1" != verify-note ] || { echo '{"type":"result","subtype":"success","is_error":false}'; exit 10; }
H
  run
  [ "$RC" != 0 ] && ! done_n || fail "passed without a verify report"
}
test_resume_after_unrelated_commit() {
  setup
  hook << 'H'
[ "$1" != rewrite-note ] || exit 1
H
  run
  echo "a typo fixed by hand" >> N.md; git commit -qm "vault backup: 2026-12-22 14:00:00" -- N.md
  git commit -q --allow-empty -m "vault backup: rewrite N b. M"
  rm "$HOOK/hook" "$HOOK/calls"; run
  [ "$(calls rewrite-note)" = 1 ] || fail "the rewrite was skipped" || return
  done_n || fail "not marked done"
}
test_failed_check_fix_resumes() {
  setup; touch "$HOOK/minor"
  hook << 'H'
[ "$1" != check-fix ] || exit 1
H
  run
  [ "$RC" != 0 ] || fail "exit 0" || return
  grep -q 'The fixed sentence' N.md || fail "the fix was thrown away" || return
  [ -z "$(git stash list)" ] || fail "the fix went to the stash" || return
  rm "$HOOK/hook" "$HOOK/calls"; run
  [ "$(calls fix-note)" = 0 ] || fail "the fix was done again" || return
  [ "$(calls check-fix)" = 1 ] || fail "the check did not run" || return
  done_n || fail "not marked done" || return
  git show HEAD~1:N.md | grep -q 'The fixed sentence' || fail "the fix was not committed"
}
limit_hook() {   # limit_hook <skill> <seconds until reset> — that skill's first session is cut off by the limit
  hook << H
[ "\$1" = $1 ] && [ ! -f "\$HOOK/limited" ] || exit 0
touch "\$HOOK/limited"; echo half-done >> N.md
t=\$(( \$(date +%s) + $2 ))
echo '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":'\$t',"rateLimitType":"five_hour"}}'
echo '{"type":"result","subtype":"success","is_error":true,"result":"You have hit your limit","total_cost_usd":0.1}'
exit 10
H
}
test_limit_wait_and_retry() {   # the stub exits 0 here: is_error alone must count as failure
  setup; limit_hook rewrite-note 3
  LIMIT_GRACE=1 LIMIT_BEAT=2 MAX_WAIT=1m run
  [ "$RC" = 0 ] && done_n || fail "not finished after the wait" || return
  says 'usage limit reached — waiting until' || fail "no line" || return
  says 'still waiting for the usage limit' || fail "no heartbeat" || return
  [ "$(calls rewrite-note)" = 2 ] || fail "not run exactly once more" || return
  ! git show HEAD:N.md | grep -q half-done || fail "the cut-off attempt was committed"
}
test_limit_during_check_fix() {
  setup; touch "$HOOK/minor"; limit_hook check-fix 2
  LIMIT_GRACE=1 MAX_WAIT=1m run
  done_n || fail "not finished" || return
  [ "$(calls fix-note)" = 1 ] || fail "the fix was done again" || return
  git show HEAD~1:N.md | grep -q 'The fixed sentence' || fail "the fix was lost" || return
  ! git show HEAD:N.md | grep -q half-done || fail "the cut-off check's edit was committed"
}
test_limit_too_far_off() {
  setup; limit_hook rewrite-note 7200
  MAX_WAIT=1h run
  [ "$RC" != 0 ] && says 'not waiting' || fail "did not stop" || return
  [ "$(calls rewrite-note)" = 1 ] || fail "ran again"
}
test_fix_adds_a_link() {
  setup; touch "$HOOK/minor"
  hook << 'H'
[ "$1" = fix-note ] || exit 0
echo "He met [[Other|the other one]] and [[Staged]]." >> N.md
printf 'FIXES applied=1 rejected=0 deferred=0\n1. APPLIED x\n' > review/N.fixes.md
echo '{"type":"result","subtype":"success","is_error":false}'; exit 10
H
  run
  done_n || fail "the fix was rejected" || return
  grep -qx 'He met the other one and Staged\.' N.md || fail "the links were not unwrapped" || return
  says 'unwrapped the link' || fail "no line"
}
test_restyle_discard_is_kept() {
  setup; touch "$HOOK/restyle"
  hook << 'H'
[ "$1" != restyle-note ] || { printf '## A new heading\n' >> N.md; echo '{"type":"result","subtype":"success","is_error":false}'; exit 10; }
H
  run
  ! grep -q 'A new heading' N.md || fail "the restyle stayed" || return
  git stash list | grep -q 'discarded restyle: N' && git stash show -p 'stash@{0}' | grep -q 'A new heading' || fail "it was destroyed"
}
test_unmerged_note_lets_others_go_on() {   # N and Other give one name two meanings
  # Other ends after N is merged, Staged after Other has failed: so Last can only start after the failure.
  setup; printf '# Last\n' > Last.md; git add Last.md; git commit -qm last
  printf 'N\nOther\nStaged\nLast\n' > review/queue.txt
  hook << 'H'
n="$(cat "$QUEUE_WORKER.txt")"
case "$1" in
  rewrite-note)
    for i in $(seq 100); do
      case "$n" in
        Other) grep -qx N "$HOOK/../repo/docs/queue-done.txt" && break ;;
        Staged) o="$(grep -rlx Other "$QUEUE_WORK" --include='*.txt' --exclude-dir=docs --exclude-dir=review | head -n 1)"
          [ -n "$o" ] && [ -f "${o%.txt}.rc" ] && sleep 1 && break ;;
        *) break ;;
      esac; sleep 0.1
    done
    echo rewritten >> "$n.md"; case "$n" in Staged|Last) ;; *) printf '{"names": {"x": "%s"}}\n' "$n" > link_names.json ;; esac ;;
  verify-note) echo "Supported: 1" > "review/$n.verify.md" ;;
  audit-note) printf 'TALLY claims=3 major=0 minor=0\nPAGES READ: x\n' > "review/$n.blind.md" ;;
esac
echo '{"type":"result","subtype":"success","is_error":false}'; exit 10
H
  OUT="$(PATH="$TMP/bin:$PATH" JOBS=2 QUEUE_POLL=0.2 QUIET=1 timeout 60 bash ./rewrite-queue.sh 2>&1)"; RC=$?
  [ "$RC" -eq 1 ] || fail "exit $RC" || return
  [ "$(grep -c 'could not be merged into drafts' <<< "$OUT")" -eq 1 ] || fail "not one unmerged note" || return
  grep -qx Last docs/queue-done.txt || fail "no note was started after the failure" || return
  [ "$(grep -cxE 'N|Other|Staged' docs/queue-done.txt)" -eq 2 ] || fail "N and Staged were not merged, or Other was" || return
  [ "$(git branch --list 'queue/*' | wc -l)" -eq 1 ] || fail "its branch is gone" || return
  [ -z "$(git status --porcelain)" ] || fail "the vault was left mid-merge"
}
test_held_note_resumes_at_the_audit() {   # side by side: its second run must not rewrite it
  setup
  hook << 'H'
n="$(cat "$QUEUE_WORKER.txt")"
case "$1" in
  rewrite-note) echo rewritten >> "$n.md" ;;
  verify-note) echo "Supported: 1" > "review/$n.verify.md" ;;
  audit-note) m=1; [ ! -f "$HOOK/mended" ] || m=0
    printf 'TALLY claims=3 major=%s minor=0\nPAGES READ: x\n' $m > "review/$n.blind.md"; [ $m = 0 ] || echo '### 1. GAP · MAJOR · x' >> "review/$n.blind.md" ;;
  fix-note) echo "A fix $(date +%N)." >> "$n.md"; printf 'FIXES applied=1 rejected=0 deferred=0\n1. APPLIED x\n' > "review/$n.fixes.md" ;;
  check-fix) printf 'CHECK problems=0 repaired=0\n' > "review/$n.check.md" ;;
esac
echo '{"type":"result","subtype":"success","is_error":false}'; exit 10
H
  side() { OUT="$(PATH="$TMP/bin:$PATH" JOBS=2 QUEUE_POLL=0.2 QUIET=1 timeout 60 bash ./rewrite-queue.sh 2>&1)"; RC=$?; }
  side; grep -q '^N	' docs/queue-held.txt || fail "not held" || return
  sed -i.bak '/^N	/d' docs/queue-held.txt; rm -f docs/queue-held.txt.bak; git commit -qam retry; touch "$HOOK/mended"
  side; done_n || fail "not done the second time" || return
  [ "$(calls rewrite-note)" -eq 1 ] && [ "$(calls verify-note)" -eq 1 ] || fail "it was rewritten again"
}
test_alias_ruling_is_committed() {   # a session that settles a shared name does it in site_search.json
  setup; echo '{}' > site_search.json; git add -A; git commit -qm search
  hook << 'H'
[ "$1" != verify-note ] || echo '{"ambiguous": ["x"]}' > site_search.json
H
  run
  done_n || fail "not done" || return
  git show HEAD:site_search.json | grep -q ambiguous || fail "the ruling was left uncommitted"
}
test_fault_in_drafts_starts_nothing() {
  setup; echo 'import sys; sys.exit("--no-content" in sys.argv)' > audit.py; git commit -qam fault
  OUT="$(PATH="$TMP/bin:$PATH" JOBS=2 QUEUE_POLL=0.2 QUIET=1 timeout 30 bash ./rewrite-queue.sh 2>&1)"; RC=$?
  [ "$RC" -eq 1 ] && says 'no note is started' && [ ! -f "$HOOK/calls" ] || fail "exit $RC: a note was started"
}

one() {   # one <test> — run it and report, in a subshell of its own
  WHY=""; OUT=""
  if "$1"; then echo "ok    ${1#test_}"
  else
    echo "FAIL  ${1#test_}: ${WHY:-?}"
    [ -z "${VERBOSE:-}" ] || printf '%s\n' "$OUT" | sed 's/^/        /'
  fi
}
# Four cases at a time (each has its own repository), in batches: bash 3.2 on a Mac has no `wait -n`.
n=0
for t in $(declare -F | awk '$3 ~ /^test_/ {print $3}'); do
  if [ $# -gt 0 ]; then
    want=""; for w in "$@"; do [[ $t != *"$w"* ]] || want=1; done; [ -n "$want" ] || continue
  fi
  n=$((n + 1))
  ( trap - EXIT; one "$t" ) > "$TMP/result.$t" 2>&1 &
  [ $((n % 4)) -ne 0 ] || wait
done
wait
cat "$TMP"/result.test_* 2> /dev/null
passed=$(cat "$TMP"/result.test_* 2> /dev/null | grep -c '^ok ')
echo "$passed passed, $((n - passed)) failed"
[ "$n" -gt 0 ] && [ "$passed" -eq "$n" ]
