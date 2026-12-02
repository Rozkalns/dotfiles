# Reviewer Comprehension Gate – Make the Human Understand, Not Skim-Trust the AI

## Context

Real incident on a white-label product. A migration copied the vendor's global policy-text rows verbatim into a white-label reseller's row, so six of seven policy tabs showed the vendor's own brand name to the reseller's clients – a production white-label leak. An AI code review of that migration passed it clean. The operator skimmed the AI's findings, saw a green result, and trusted it.

The defect was **diff-invisible**. The line that did the damage –

```php
$text = (string) ($spanish[$tab] ?? '');   // migration :144
```

– reads a global tab into a reseller tab. Nothing on that line, or anywhere in the diff, tells a reviewer that (a) the global rows contain the vendor's brand name, or (b) this reseller is white-label. You only see the bug by leaving the diff: open the DB, read what that content actually contains, then check what kind of reseller it is. No diff-scoped review – AI **or** human – reliably catches this, because the evidence is not in the diff.

The key realisation from the post-mortem: the operator **had the reflex** to catch it. Walked through it after the fact in seconds – "copies global Spanish → what's in it? → check DB → vendor brand everywhere → is this reseller white-label? → yes → big no-no." The knowledge and the instinct were both present. They just never **fired** during the real review, because nothing forced them to. Skim, looks clean, AI agrees, done.

So the gap is not knowledge and not the AI's diff-scoped competence (the mechanics genuinely were clean, which is why it passed). The gap is that the review path lets a human rubber-stamp AI findings **without engaging**, and offers no moment that converts a reflex-in-principle into a reflex-executed-under-time-pressure.

## Problem

`task-code-review` produces findings and hands them to the operator to accept. There is no step that makes the operator **demonstrate they understood** the change before trusting the result. Consequences:

- **Skim-and-trust is the path of least resistance.** A green AI result plus time pressure equals a rubber stamp. The operator never has to produce anything, so they never have to think.
- **Diff-invisible defects have no catcher.** The class of bug that needs runtime data, audience, or history to see (white-label leaks, data-state assumptions, blast radius) is exactly what a diff-scoped AI review misses – and there is no mechanism that routes those to human engagement instead.
- **The AI can't self-serve the fix.** An AI-generated comprehension check inherits the AI's own blind spot: it quizzes what it understood (the mechanics), not the context it lacked (the content and audience). The one question that saves you – "who sees this, and is it right for them?" – is the question the AI didn't know to ask.

## Proposed

Add a **comprehension gate** to `task-code-review`: before the operator accepts the review, the skill asks them to explain the change back, and the AI acts as a skeptic interrogating that explanation – not as an examiner grading recall.

### Phase 1 – Explain-back gate (the core change)
- [ ] After findings are prepared and before they are accepted/posted, prompt the operator to state, in one or two sentences per risky change: **what does this change do, who is affected by it, and why is it safe for them?**
- [ ] Frame questions at the **code → content → audience** altitude, never "what does line N do?". The surface answer must be **structurally insufficient**. Bad: "what does line 144 do?" (answerable with "copies global text" – full marks, ships the bug). Good: "what content does line 144 put in front of *this reseller's* users, and is that appropriate for them?" – unanswerable without opening the DB and checking the reseller type, i.e. it forces the exact chain the operator walked post-incident.
- [ ] The operator's own reasoning trace is the template for a good question: *copies global → what's in it → who's it for → is that OK.* The generator's job is to force that chain, not to test recall of behaviour.
- [ ] If the operator can't answer "who is affected" – that **is** the finding. The gap surfaces itself.

### Phase 2 – AI as skeptic, not examiner
- [ ] The AI reads the operator's explanation and **challenges** it Socratically ("you said inherited tabs are unchanged – for a white-label, what's in those inherited tabs?"), rather than marking an answer right/wrong. This reframes the tool from "replaces my judgement" to "sharpens it", which is the actual failure being fixed.
- [ ] Never let the AI's own approval stand in for the operator's understanding – a clean AI result is an input to interrogate, not a verdict to accept.

### Phase 3 – Risk-based triggering (avoid friction)
- [ ] Only fire the gate for the **high-risk category** where diff-review is blind: migrations that write content, white-label / reseller-scoped changes, security, data-state assumptions, resolver / access-control behaviour. Trivial CRs skip it – a gate on every diff is friction people will game.
- [ ] Detect the category from the changed paths and change shape (e.g. a migration that writes to a reseller-scoped table trips the white-label check).

## Acceptance criteria

- For a high-risk change, `task-code-review` does not let the operator accept the review without an explain-back covering **what / who / why-safe**.
- Questions are generated at the code→content→audience altitude, such that a surface answer ("copies global text") is not a passing answer.
- The AI interrogates the explanation rather than grading it; a clean AI result never substitutes for the operator's own articulation.
- Trivial CRs are not gated – the mechanic is scoped to the risky category by changed-path/shape detection.
- The incident's shape is the regression test: reviewing that migration must produce a question the operator cannot answer without discovering the brand-in-global-rows / reseller-is-white-label facts.

## Scope / related

- **Lands in this skill.** The gate is a step in `task-code-review/SKILL.md`, after findings, before accept/post.
- **Pairs with `code-review-plan-first.md`.** That item front-loads a *dimension* checklist (coverage of SOLID/security/etc.); this item back-loads a *comprehension* check (did the human actually understand the risky part). Coverage vs. understanding – complementary, not overlapping.
- **The AI-review blind spot is the framing.** This is not "AI review is bad" – its diff-scoped competence is real and worth keeping. It's that diff-scoped review (human or AI) is structurally blind to data-state/audience/history defects, and the human is the only party who might hold that context. The gate exists to pull that context out of the human's head.

## Notes

- This does not teach the operator anything new. It fires reflexes they already have, under the time pressure that normally suppresses them. That's the whole value, and it's a more honest pitch than "a quiz makes you understand code".
- Guard against the AI generating questions only at the altitude it understood – the questions must probe the code's **edges** (who inherits this, what about the case not in the diff, what's the blast radius), which is where diff-invisible defects live.
- Low risk to add: it's an interrogation step layered on existing findings; it changes nothing about how findings are produced or categorised.
