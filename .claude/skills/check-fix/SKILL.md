---
name: check-fix
description: Read only what a fix changed in a nabiwiki (Sīrah vault) note — each changed paragraph before and after, against the audit finding behind it — and repair sentences the fix broke. Run by rewrite-queue.sh after fix-note, or when asked to check a fix.
---

# Check the changes a fix made

Argument: the note's name. A fix changes a few sentences in a paragraph nobody reads again as a whole, so it
can leave a broken sentence, a lost footnote, or a neighbour that no longer makes sense. You are that reading.
You are not a second audit: do not look for new sourcing errors in text the fix did not touch.

Read these three, in one turn, and nothing else unless step 2 sends you to a page:

- `review/<name>.fixcheck.md` — every changed paragraph, before and after. "Look at" lines are a script's
  guesses: judge each, many are harmless. "Must be resolved" lines are always real.
- `review/<name>.blind.md` — the audit's findings;
- `review/<name>.fixes.md` — what the fixer says it did with each.

## 1. Check each change

1. **The paragraph reads as whole, correct English**: no sentence cut off or run into the next, no stray
   punctuation, nothing said twice.
2. **Every claim still has its footnote.** A footnote the old sentence carried is still there, unless the
   finding was about that footnote or its claim was removed.
3. **The neighbours still mean what they meant.** Words that point back ("in that time", "he", "the second
   of these", "another report") must still point at the same thing after the change.
4. **Each APPLIED finding is really applied**, and the new wording says what the finding's Arabic says, with
   the right subject, number and qualifier.
5. **Nothing else changed**: an edit no finding asked for, unless it only follows from one that did (a
   definition for a new footnote, a sentence moved to its right section).

## 2. Repair what is clear

Repair in the note, with the smallest Edit that does it: join or split the sentence, put back the lost
footnote, replace "in that time" with the time it meant, undo an edit no finding asked for (the old text is in
front of you). If a repair depends on what a page says, print that page once
(`python3 audit.py --page S 4:16 --out review/<name>.check-S.txt`) and follow it. Edit only `<name>.md`: no
ledger, no other file but your report. Never change the frontmatter's tags, aliases or title, a heading, or a
link target. What you cannot settle from the three files and the page, leave, and count it as not repaired.

## 3. Report

Write `review/<name>.check.md`. The queue script reads the first line, so it must be exactly this:

```
CHECK problems=<n> repaired=<n>
1. REPAIRED · Change 3 — "he led them, In a separate report": split into two sentences, [^musl274] restored
2. LEFT · Change 5 — finding 2 is marked applied, but the sentence still says …
```

One line per problem. A clean fix is the usual result: `CHECK problems=0 repaired=0` and nothing more.
