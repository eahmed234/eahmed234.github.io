# What a reader expects of a note

A note can be right in every clause and still mislead by what it leaves out: a page on ʿUmar ﵁ with no Badr, no
caliphate and no death. This list says what a reader of each type of note will look for. It is used three
times: by the rewrite (what to write), by the verify (what was missed) and by the blind audit (a **GAP**).
`python3 audit.py --packet` prints the right section; `python3 audit.py --chapters "<note>"` prints it with the
chapters the books give to a person.

It asks for nothing the five books do not say. For each topic there are three outcomes:

- **the books say it** → the note says it, in proportion to the subject, with its footnote;
- **it does not apply** (a Companion who did not emigrate) → nothing;
- **the books were looked in and do not say it** → nothing, or one plain clause where a reader would be puzzled
  by the silence ("The year is not recorded."). It is never filled from general knowledge.

A topic told at length in another note gets one or two sentences and the link, not a second telling.

## person

1. **Who he or she is**, in the first sentence of the lead: what a reader would know the person for.
2. Name, lineage, clan; parents, spouses and children where the books name them.
3. Acceptance of Islam: when, and the story if there is one.
4. What the person suffered or did in Makkah; emigration to al-Ḥabashah and to Madinah; the brotherhood.
5. **The campaigns**: at least Badr, Uḥud, al-Khandaq, al-Ḥudaybiyah, the Conquest, Ḥunayn and Tabūk, where the
   books place the person there (or say he missed one, and why), and any command or banner he held.
6. The event the person is known for, when it happened to him or her (the slander of ʿĀʾishah ﵂, the shield of
   Ṭalḥah ﵁ at Uḥud), and Qurʾān said to have come down about the person.
7. For a wife of the Prophet ﷺ: the marriage, and her place in his household.
8. Merits: what the Prophet ﷺ said of the person, the Ṣaḥīḥayn first.
9. Part in what followed the Prophet's ﷺ death: office, caliphate, conquests, the fitnah. **In outline** — a
   paragraph or two for a caliph, a sentence or two for others. This is the person's life, so the scope rule
   on post-prophetic *event* notes does not exclude it.
10. Death: year, place, cause, age, who prayed over him or her, burial.

The infobox says the same: `death_hijri` (or `death`) and, for a person placed in major campaigns, `battles`
naming the major ones, not only the minor ones.

For a person about whom the books have a few lines, the note is those few lines; most of this list does not apply.

For an angel (Jibrīl ﵊): who he is and his names; how he brought the revelation, and the forms he was seen in; the
Prophet's ﷺ two sights of him in his own form; his part in each event of the Sīrah, in order, one or two sentences
and the link; the ḥadīth in which he asked about Islām, *īmān* and *iḥsān*; the Companions who saw or were greeted by
him; the verses that name him. For an opponent: what he said and did against the Prophet ﷺ, the verses said to concern
him, and his end.

## prophet

The note on the Prophet ﷺ is the summary of his life and the way in to every other note: a reader who reads
only this page should know the whole outline. It is written from the ledgers and the finished event notes,
each stage in a short section with its link:

1. Lineage and parents; birth; the fosterage; the deaths of his mother and grandfather; Abū Ṭālib.
2. Life before the mission: the journeys to al-Shām, the marriage to Khadījah ﵂, the rebuilding of the Kaʿbah.
3. The first revelation; the call in secret and in public; the persecution; al-Ḥabashah; the boycott.
4. The deaths of Khadījah ﵂ and Abū Ṭālib; al-Ṭāʾif; the Isrāʾ and Miʿrāj; the pledges of al-ʿAqabah.
5. The Hijrah; the mosque, the brotherhood, the document of Madinah, the change of qiblah.
6. The campaigns in outline: Badr, Uḥud, al-Khandaq, al-Ḥudaybiyah, Khaybar, the Conquest, Ḥunayn, Tabūk.
7. The letters to the kings and the delegations; the Farewell Pilgrimage.
8. His last illness, death and burial.
9. His wives and children; his appearance and character, where a ledger has them.

## event

1. In the lead: what happened, when, where, who faced whom, how it ended, and why it happened.
2. The cause, as the books give it.
3. The sides: commanders, numbers, banner, the deputy left over Madinah.
4. The course of the event in order, with the turning point.
5. The outcome: the dead on each side, captives, spoils, terms.
6. Qurʾān the books say came down about it.
7. What it led to next, where the chapter says so.
8. Disputes of date and number, after the story and not inside it.

## topic

One side of the Prophet ﷺ that the books treat in a run of chapters: his appearance, his character. Its source
is **every** chapter on the pages named in `primary_source`, so its ledger is finished (`DONE`) only when the
last of those pages has been read; pages left out of the list belong to another note.

1. In the lead: what the reports agree on, in a few sentences a reader can picture.
2. One section for each feature or quality, joining the chapters that belong together, not one per chapter.
3. The Ṣaḥīḥayn's reports first, with the Companion who gave the description.
4. Where descriptions differ, how the books reconcile them.
5. Signs and marvels reported of him, each with the verdict on it beside it, a weak one called weak.
6. A variant wording only where it changes the picture: a reader wants a page of about 2,000 to 3,000 words,
   not every chain.
7. For something he did day by day (his prayer, fasting, food, clothing, sleep, home, travel, judgements): what he
   did, what he said about it, and the Companion who saw it, so that the reader can picture an ordinary day. It is an
   account of him, not a book of rulings: the jurists' differences stay out, except where two practices are both
   reported of him, which is said in a sentence.
8. For his miracles: the ones in the Ṣaḥīḥayn first and at most length; of the rest, those the page calls sound or
   good, then a few well-known ones with the verdict beside each. What has its own entry gets a sentence and the link.

## group

1. Who they are and where they lived; lineage.
2. Their chief men and the people of the group who have notes.
3. Their alliances, and their dealings with the Prophet ﷺ in order: war, treaty, delegation, Islam.
4. How their part in the Sīrah ended.

For Companions grouped by an office or an occasion (the scribes, the envoys, the governors, the first Muslims, the three
left behind from Tabūk): in the lead, what joins them and how many the books name; then the members, each with what the
books say of him **in this role** and the link to his note, not his biography; how the Prophet ﷺ chose, instructed or
judged them; the events and verses they belong to; where the books differ over who counts. A roster may be a list or a
table. For the wives, the children and the household: the order and number, the disputes over them, and what was
common to all; what belongs to one of them is in that one's note.

## place

1. Where it is, as the books place it.
2. What happened there in the Sīrah, in order, each with its link.
3. Merits or rulings the books report of the place.

## text

1. What the sūrah is: Makkan or Madinan, as the books say, and the occasion of its coming down.
2. Each verse with an occasion in the books: the verse, the occasion, the people, the link to the event.

## source

1. The author, his dates, the work and what it covers, as the books themselves give them.
