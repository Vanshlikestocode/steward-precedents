# Steward precedents: design

Process: `~/.claude/design-ops/DESIGN_RULEBOOK.md` (Gates 1-4), skill `product-art-direction`.
Assumptions are marked (A). Working name for the site: **Precedent** ("stewards' decisions, looked up").

## Brief: the 10 questions

1. **What is it?** "The stewards just gave X a penalty. What did they do last time something like this
   happened?" You describe an incident (or pick one), and it finds the most similar past stewards'
   decisions, shows what they got, and predicts the penalty with a probability.
2. **Who uses it?**
   - Fans and F1 writers during or right after a session, arguing about consistency. Phone, second
     screen, a few minutes at a time, every race weekend.
   - Sim-racing league stewards on a desktop after a league race, judging 5-20 incidents in one long
     session with no precedent book (A: league stewards work at a desk with the replay open).
3. **Industry?** Motorsport officiating. Its people trust the FIA's own artifacts: the decision
   document (numbered fields, Fact / Infringement / Decision / Reason), the regulation article
   numbers, the track map with turn numbers, and the flag signals. They distrust TV graphics and
   anything that hides its source.
4. **Personality?** Judicial, evidential, even-handed. It must **not** feel like a betting app, a TV
   broadcast package, or an "AI assistant" that answers without showing its sources.
5. **Colour system?** "Run-off": the colours of the track edge where incidents happen.
   - Base is sun-bleached run-off concrete (light grey), the track itself is asphalt (near-black
     ribbon), and the decision documents are paper sheets laid on top.
   - One accent: **kerb red**. It means "the incident in question": the selected pin, the predicted
     penalty, the live case. Nothing decorative is red.
   - Penalty severity is coded the way stewards code it, with the flag language, as pattern before
     colour: no further action = open outline, warning / reprimand = the black-and-white diagonal
     flag, time penalty = solid asphalt with the seconds printed, grid / drive-through / DSQ = solid
     asphalt with a kerb-red rule. Readable in greyscale.
   - Different from every current project: Stintcast is hi-vis yellow on paper and black; the others
     are dark bases with a warm accent. This one is a light concrete base with a red that comes from kerbs.
6. **Typography?**
   - **Barlow** (a grotesk drawn from road and highway signage) for UI and numbers, with tabular
     figures. Barlow Semi Condensed for dense case tables and pin labels.
   - **Source Serif 4** only for text quoted from decision documents: the evidence reads like a law
     report, and the serif marks "this is the stewards' words, not ours".
   - Scale 1.25, weights 400 / 500 / 700.
7. **References?**
   - The FIA decision document: numbered fields and the To / From header. We take the field grid
     (Fact, Infringement, Decision, Reason) for every case card.
   - Law reports and case digests (headnote, then held, then citations). We take the "held" line and
     the cited-article chips.
   - Circuit maps in race programmes and marshal-post diagrams: thin track line, turn numbers in small
     circles, post numbers along the edge. We take the turn-number roundels and pins at corners.
   - Track-limits monitoring sheets (lap / turn / time tables). Density and plain ruled tables.
   - Weather-station style probability bars: a single horizontal bar split by outcome.
8. **Components?**
   - Circuit map with turn roundels and incident pins (signature), penalty glyphs (flag-language
     patterns), case card (document field grid), precedent stack, probability bar split by penalty.
   - Incident composer (text area + offence/session pickers, sample incidents), exam ledger
     (timestamped prediction, decision, hit/miss), scorecard tables, season/offence filters.
   - States: loading the index, no close precedent (similarity below threshold: say so), live
     prediction pending decision, scored, error loading data.
9. **How is information organised?**
   - Home is the lookup itself: the map of the current weekend's circuit with past incidents pinned at
     their corners, and the composer beside it. The answer replaces nothing: the prediction appears
     with its precedents under it.
   - `/exam`: the Abu Dhabi live exam ledger. `/scorecard`: held-out results, baseline, and where it is
     wrong. `/case/<id>` is a drawer, not a page.
   - Hierarchy on an answer: predicted penalty and its probability first, the 5-8 precedents second
     (closest first, each with its outcome glyph and the document link), the reasoning third.
10. **What makes it different?** The precedents are the reasoning. The prediction is built visibly
    from the stack of past decisions: each retrieved case drops into the probability bar with its
    weight, so you watch "what the stewards did last time" turn into a number. The circuit with
    every incident pinned at its corner is the canvas behind it.

## Mode per surface

| Surface | Mode | Why |
|---|---|---|
| Home (lookup + map) | Operate with a Persuade first viewport | The tool working on a real incident is the pitch |
| Live exam | Read, updated live | A ledger people come back to during the weekend |
| Scorecard | Read | Trust is earned by reading the evidence, including the misses |

## Directions considered

| | Direction | Verdict |
|---|---|---|
| A | **Run-off.** Concrete grey base, asphalt track ribbon, paper case sheets, kerb red as the one accent, flag-language penalty glyphs. Signature: precedents dropping into the probability bar beside the pinned circuit. | **Chosen.** Every colour is something at the edge of a track where incidents happen; light and readable in daylight; unlike every other factory site. |
| B | Stewards' room at night: walnut panelling, green baize, brass. | Rejected: reads as a gentlemen's club, and a dark warm base is the formula the user called generic. |
| C | FIA document clone: white A4, blue letterhead, Arial. | Rejected: impersonates the FIA's own document styling (trademark and look-alike risk) and is visually flat. |

## Signature

**The precedent stack filling the verdict bar.** When you submit an incident:
1. The closest past cases slide in as paper slips, closest first, each with its similarity and its
   penalty glyph.
2. As each slip lands, its weight flows into the horizontal verdict bar, segment by segment.
3. The bar settles on the predicted penalty, the model's calibrated probability and the baseline
   beside it ("most common for this offence: 5 s, 41%").

The circuit map behind it pins the precedents that happened at this track at their corners. This is
the only bold element; everything else is quiet tables and rules.

## Tokens

Defined in `web/src/app/globals.css` (`@theme`). Contrast checked with
`~/.claude/skills/intelligent-design-system/scripts/contrast.py`; all text pairs pass 4.5:1 (asphalt on concrete 11.7, muted on concrete 5.0, faint on paper 5.1, kerb on concrete 5.0, kerb on paper 6.6).

| Role | Value | Use |
|---|---|---|
| `concrete` (bg) | #DAD7D0 | page base, map ground |
| `paper` (surface) | #F7F5F0 | case slips, panels |
| `raised` | #FFFFFF | composer field |
| `line` | #ABA69C | decorative rules only; input and control borders use `muted` (3:1+) |
| `asphalt` (fg) | #1C1D1F | text, track ribbon, solid glyphs |
| `muted` | #55585D | secondary text |
| `faint` | #66696E | captions on paper only |
| `kerb` (accent) | #A8221B | the incident in question, predicted penalty, focus ring |
| `kerb-tint` | #F2D9D5 | selected row wash |
| `go` | #2F6B3A | correct prediction |
| `amber` | #8A5A00 | pending / partly right |

## Motion

- Slips enter with a short slide and settle (180-240 ms, ease-out), staggered 60 ms: each one is a step
  in the computation, so the stagger explains the result.
- Verdict bar segments grow as slips land; the probability counts up once.
- Map pins drop on first view of a circuit only. Everything respects `prefers-reduced-motion`
  (instant states, no stagger).
