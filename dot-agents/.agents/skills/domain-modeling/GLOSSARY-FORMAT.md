# GLOSSARY.md format

## Structure

```md
# {Product name} glossary

{One or two sentences: what the product is and who uses these words.}

## {Group, for example Students}

**Kartīte** (student card):
The permanent profile of one **Skolēns**: what helps, what shuts them down, and their timeline.
_Code_: `Student`
_Avoid_: profils, lieta

**Novērojums** (observation):
A short note a staff member writes about one **Skolēns**.
_Code_: `Observation`
_Avoid_: ieraksts, piezīme
```

## Rules

- **The heading is the word users see.** In a Latvian app that is the Latvian word. Put the English gloss in brackets after it, so code, specs and agents can use the same name.
- **Be opinionated.** When several words exist for one concept, pick the best one and list the others under `_Avoid_`. Include words that today's code or copy still use.
- **Keep definitions tight.** One or two sentences. Say what it IS, not what it does.
- **`_Code_` names where the concept lives**: the model, enum or table. Leave it out when no single class holds the concept. If the code name disagrees with the term, still list it: the mismatch is visible, and the rename is tracked elsewhere.
- **Bold other glossary terms inside a definition**, and let the sentence say how the two relate.
- **Only terms specific to this project.** General programming ideas (timeouts, queues, caches) do not belong, even if the project uses them a lot.
- **Group terms under subheadings** when clusters appear. A flat list is fine while the glossary is small.
- **Write in clear, simple English**, apart from the terms themselves.
