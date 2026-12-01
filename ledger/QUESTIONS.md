# Questions for the owner

The short list of points that need the owner's ruling: those whose answer would change what a note asserts
(a name, a date, a speaker, an attribution the note now states), and those that recur across notes, so that
one ruling settles many. `python3 audit.py --sheet "<note>"` prints a note's open questions at the top of its
sheet, and `python3 audit.py --questions` lists every note that has any.

**Agents no longer add to this file.** A point a session cannot settle goes to `docs/deferred.md`, with the
cautious reading the note takes; only the session running the queue raises a point here, when it meets the
test above. The 70 points of the old per-note backlog that did not meet it were moved to `docs/deferred.md`
on 2026-12-01.

- One `## <note name>` section per note (the file name without `.md`); `## General` for questions that
  recur across notes.
- An open question is `- [ ]`. A `suggested:` line, where there is one, is the reading the page's own
  evidence points to; a yes adopts it. When you rule, change the item to `- [x]` and write the ruling after
  `→` — by hand, or with `python3 review_questions.py`, a local page that shows each question with its
  ledger entries and source page and writes the ruling here for you. A ruling that will recur (a name, a
  phrase, a tagging rule) is also recorded in `ledger/GLOSSARY.md`.
- Until a question is answered, the note follows the reading stated under "now:".

## General

- [x] **«أبو عمرو» beside Ibn Ḥazm / Ibn Hishām** (*Subul* 4:14, 4:15, 4:17, 6:11, 6:16), against «أبو عمر» beside the same authorities (4:14 «أبو سعد وأبو عمر», 4:172, 4:176; 3:363–364). One man printed two ways — Abū ʿUmar or Abū ʿAmr? Affects Buwāṭ, al-ʿUshayrah, al-Abwāʾ, Sayf al-Baḥr, ʿAbdillāh b. Jaḥsh and any note that names him.
  suggested: Abū ʿUmar. Both forms stand on the same page (4:14) beside the same names, so one is a misprint; *Subul* prints «أبو عمر بن عبد البر» ten times and «أبو عمرو بن عبد البر» twice, and al-Muʾākhāh (3:363) already identifies «أبو عمر» as Ibn ʿAbd al-Barr.
  now: written "Abū ʿAmr", as printed, wherever the page prints «أبو عمرو». → Ruling (owner, 2026-12): Abū ʿUmar (Ibn ʿAbd al-Barr); «أبو عمرو» beside these authorities is a slip for «أبو عمر». Notes and ledger English write "Abū ʿUmar" (applied in Buwāṭ, al-ʿUshayrah, al-Abwāʾ, Sayf al-Baḥr, ʿAbdillāh b. Jaḥsh and Banī al-Naḍīr, 4:323); snippets keep the print; "Ibn ʿAbd al-Barr" is not added where the cited page does not print it; Abū ʿAmr al-Shaybānī (4:331) is another man. Recorded in `ledger/GLOSSARY.md`.
- [x] **Square brackets inside the *Subul* matn with no footnote** (3:343 «[موسى بن عقبة: هما ابنا رافع بن عمرو بن أبي عمرو]»; 4:179 «[وهم قوم عبد الله بن سلام …» and «[قريظة والنضير وبني قينقاع]»; 6:13 «[على عشرة أميال من الجحفة …]», «[بني نوفل]»; also 3:369, 6:11, 6:16–18). Are such words the author's text (cite as matn) or the editors' (cite as taḥqīq)? The notes now disagree: Bināʾ al-Masjid and ʿUbaydah call them the editors' insertion; Banī Qaynuqāʿ cites them as plain matn.
  suggested: cite them as matn and say nothing about who supplied them, unless the page's own footnote explains the bracket. Where the edition does explain its brackets it says the words are missing from one or more manuscripts and supplied from the others or from the ḥadīth works («ما بين المعكوفين سقط في أ، ب» 11:371; «… سقط في أ» 11:386; «… سقط من أ، ب، ج، وأثبتناها من المراجع الحديثية» 9:49), so a bracket marks a manuscript difference, not the editors' own words.
  now: treated differently note by note (see the three notes' entries below). → Ruling (owner, 2026-12): as suggested. Bracketed words in the matn with no editors' footnote explaining them are the author's text: cite them as matn and say nothing about who supplied them. The editors' footnotes are still taḥqīq. Recorded in `ledger/GLOSSARY.md`.
- [x] **Hijrī-year tags.** When a page gives only "N months from his hijrah" and no year, may a note carry a year tag (`2-ah`) as arithmetic, like the Gregorian exemption?
  now: existing tags kept, none added. → Ruling (owner, 2026-12): a note may carry a year tag only when a cited page states the year, or the page dates the event by a count of months from the hijrah and/or a named month and nothing the note reports would put it in a different year. That case is arithmetic, like the Gregorian exemption: the hijrah is counted from Rabīʿ al-Awwal of year 1, so a count of up to 10 months is year 1, 11–22 year 2, 23–34 year 3, and so on; the month and the count must agree. Views in different years, or only a relative date, mean no tag. Refinement (owner, 2026-12): a rival date that the cited page itself rejects (the author, or the authority he quotes, calls it an error, weak, or not the sound view) does not block the tag; a rival the page merely reports alongside still does. Applied: Taḥwīl al-Qiblah `2-ah` (3:373), Ghazwat Badr al-Mawʿid `4-ah` (4:339), Sariyyat al-Rajīʿ `3-ah` (6:39, year stated).
- [x] **Aliases.** Which `aliases` need a source?
  now: (not asked before; recorded with the rulings of 2026-12). → Ruling (owner, 2026-12): spelling variants and plain English renderings need no source; a substantively different name stays only if a cited page gives it.

## Ghazwat Dhī Amr

- [x] **S4.176.09 — who says «لن يلاقوك ولو سمعوا بسيرك هربوا في رؤوس الجبال وأنا سائر معك».** The page prints «فأدخل على رسول الله ﷺ فأخبره من خبرهم، قال: قال لن يلاقوك…» and does not name the speaker.
  suggested: Jabbār. He is the one just brought in who «أخبره من خبرهم»; the speaker promises «وأنا سائر معك», and the next clause is «فأخذ به جبار طريقا».
  now: the note gives the words to Jabbār ("he told him of the enemy: they would not meet the Muslims … he would travel with them"). → Ruling (owner, 2026-12): the speaker is Jabbār; the note stands.

## Ghazwat Safawān

- [x] **S4.16.02 — where Ibn Ḥazm's words end.** «وقال ابن حزم: بعدها بعشرة أيام خرج رسول الله ﷺ في ربيع الأول على رأس ثلاثة عشر شهرا … من مهاجره». Either all of it is Ibn Ḥazm's, or his words end at «بعشرة أيام» and the date is al-Ṣāliḥī's own.
  suggested: credit Ibn Ḥazm only with "ten days after al-ʿUshayrah" and give the Rabīʿ al-Awwal / thirteen-month date without a name. "After al-ʿUshayrah" cannot be Rabīʿ al-Awwal at thirteen months, since 4:17 puts al-ʿUshayrah in Jumādā at sixteen months; the page's first tanbīh says it is Ibn Saʿd who puts this expedition before al-ʿUshayrah, and Ibn Saʿd dates Buwāṭ by the same Rabīʿ al-Awwal / thirteen months (4:15). Either way the event is in year 2, so the `2-ah` tag stands under the year-tag ruling.
  now: the note and `date_hijri` credit the date to Ibn Ḥazm. → Ruling (owner, 2026-12): as suggested. Ibn Ḥazm is credited only with "ten days after al-ʿUshayrah"; the Rabīʿ al-Awwal / thirteen-month date is the narrative's own. Note body, `date_hijri` and the ledger's English corrected; the `2-ah` tag stands.

## Ghazwat Buwāṭ

- [x] **S4.15.01, S4.15.04 — «أبو عمرو».** See General.
  now: "Abū ʿAmr". → General ruling: Abū ʿUmar; note and ledger English corrected.
- [x] **Tag `2-ah`.** The page gives "thirteen months from his hijrah" and no year. See General.
  now: tag kept. → Year-tag ruling (General): the tag stands. Ibn Saʿd's Rabīʿ al-Awwal at thirteen months is year 2 and the month agrees; the other view (Abū ʿAmr, Ibn Ḥazm) names only Rabīʿ al-Ākhir, and nothing the note reports puts it in another year.

## Ghazwat al-Suwayq

- [x] **S4.174.06 — «فبعث رجلًا من قريش فأتوا…».** The page prints the singular «رجلًا» ("a man"), and every verb after it is plural («فأتوا … فحرقوا … ووجدوا … فقتلوهما»).
  suggested: read «رجالًا» ("men"), as the plural verbs require; the note's "men" then stands.
  now: rendered "sent men of Quraysh". → Ruling (owner, 2026-12): read "men", as the plural verbs require; the note stands.
- [x] **Tag `2-ah`.** The page gives «على رأس اثنين وعشرين شهرا» without saying from what, and no year. See General.
  now: tag kept. → Year-tag ruling (General): the tag stands. 4:174 dates it Sunday 5 Dhū al-Ḥijjah at the head of twenty-two months, and 4:172 gives Ibn Isḥāq the same; twenty-two months is year 2 and Dhū al-Ḥijjah is the twenty-second month.

## Ghazwat al-Abwāʾ

- [x] **S4.14.04 — «أبو سعد وأبو عمر».** Abū ʿUmar here, Abū ʿAmr elsewhere on the same page (4:14.02, .07). See General.
  now: as printed. → General ruling: Abū ʿUmar throughout; S4.14.02 and .07 corrected in the note and the ledger's English.

## Bināʾ al-Masjid al-Nabawī

- [x] **S3.343.02 — «فقال [موسى بن عقبة: هما ابنا رافع بن عمرو بن أبي عمرو]».** Mūsā b. ʿUqbah's name and words stand in square brackets in the printed matn, with no footnote on the page. See General (square brackets).
  now: attributed to Mūsā b. ʿUqbah, cited to 3:343, "in words the editors supply in brackets". → General ruling (square brackets): cited as 3:343 matn; the phrase removed, and the "passage that the editors supply in brackets" at 3:344 stated plainly as al-Samhūdī's words.

## al-Muʾākhāh

- [x] **S3.363 / S3.364.08 — «ضمرة بن سعيد» / «حمزة بن سعيد».** The same authority, in the same company (al-Zuhrī, Ibrāhīm al-Taymī, via Ibn Saʿd), printed Ḍamrah at 3:363 and Ḥamzah at 3:364.
  suggested: Ḍamrah b. Saʿīd. *Subul* prints «ضمرة بن سعيد» twice (3:363, and «موسى بن ضمرة بن سعيد عن أبيه» via Ibn Saʿd) and «حمزة بن سعيد» only at 3:364; *al-Iṣābah* has «ضمرة بن سعيد» six times and «حمزة بن سعيد» never.
  now: Ḥamzah b. Saʿīd in the body, as 3:364 prints it (the 3:363 footnote has Ḍamrah). → Ruling (owner, 2026-12): Ḍamrah b. Saʿīd; note body and ledger English corrected. Recorded in `ledger/GLOSSARY.md`.

## Sariyyat ʿUbaydah b. al-Ḥārith ilā Baṭn Rābigh

- [x] **S6.13.03 — «[على عشرة أميال من الجحفة وأنت تريد قديدا على يسار الطريق، وإنما]»** stands in square brackets inside the matn, with no footnote on the page. See General (square brackets).
  now: the ten miles from al-Juḥfah is stated, with a footnote calling the bracketed words "the editors' insertion within the text"; the Qudayd road is left out. → General ruling (square brackets): the ten miles from al-Juḥfah and the Qudayd road stated as 6:13 matn; the footnote's "editors' insertion" removed.

## Sariyyat Saʿd b. Abī Waqqāṣ ilā al-Kharrār

- [x] **Title.** The page prints «الخزاز» (vowelled «الخزّاز», glossed «بفتح الخاء المعجمة وتشديد الزاي الأولى»), i.e. al-Khazzār; the note's file name and title say al-Kharrār.
  now: the body writes al-Khazzār as printed; the title is left. → Ruling (owner, 2026-12): the place printed «الخزاز» at *Subul* 6:15 is al-Kharrār — the edition's own chapter heading and *al-Bidāyah* print «الخرار». Title and body say al-Kharrār.

## Ghazwat Banī Qaynuqāʿ

- [x] **S4.179.01–10 — the bracketed opening passage.** On 4:179 a square bracket opens at «[وهم قوم عبد الله بن سلام، وكانت يوم السبت للنصف من شوال على رأس عشرين شهرا …» and a second at «[قريظة والنضير وبني قينقاع]»; only one closing bracket is printed, so the bracket may cover the whole opening passage (date, allies, the three divisions), not only the three names. See General (square brackets). The date is also given at 4:172 (Ibn Saʿd) and 4:181 («في نصف شوال سنة اثنتين، كما تقدم»), outside any bracket.
  now: the whole passage is stated and cited as 4:179 matn, the brackets not mentioned. → General ruling (square brackets): cited as 4:179 matn; the note stands.

## Ghazwat Banī Sulaym

- [x] **Year tag.** The note carries `2-ah`; see General (month-counts and the year tag).
  now: tag kept. → Year-tag ruling (General): no tag. The page's views fall in different years: Ibn Isḥāq Shawwāl of year 2; Ibn Saʿd mid-Muḥarram at twenty-three months (year 3), and a Banī Sulaym expedition at twenty-seven months (year 3).

## Dustūr al-Madīnah

- [x] **`location` field.** Does the note carry a `location`?
  now: (not asked before; recorded with the rulings of 2026-12). → Ruling (owner, 2026-12): Dustūr al-Madīnah carries no `location` field.
