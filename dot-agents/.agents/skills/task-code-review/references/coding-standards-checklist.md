# Review Rules by Area

Generic rules for each review area. A project overlay (see *Project overlay* in `SKILL.md`) adds the project's own rules, docs and exceptions, and wins where the two disagree. Also read the repo's own `AGENTS.md` / `CLAUDE.md` / `CONTRIBUTING.md` and the docs they point to.

## Architecture

- The project's coding style (PER Coding Style 3.0 / PSR-12 for PHP)
- SOLID principles adherence
- Dependency direction: outer layers depend on inner layers, never the reverse (domain must not depend on infrastructure or presentation)
- Controllers orchestrate only – no business logic
- Constructors: static dependencies only (never IDs, dates, DTOs in services/repos). Exception: DTOs/VOs/Command objects themselves may have runtime data.
- Domain layer must be entry-point agnostic – behavior unchanged regardless of entry point
- No new features in folders the project marks as deprecated

## Reusability (DRY)

- No copy-pasted logic – duplicated blocks across files/methods should be extracted to a shared helper
- Existing framework helpers/services/value objects used instead of hand-rolling equivalents (search before reinventing – date formatting, HTTP client, caching, loaders, etc.)
- New abstraction earns its place – extract on genuine repetition, not speculative single use (avoid premature/over-abstraction)
- Shared constants/enums instead of repeated magic literals
- Generalizable logic placed where siblings can reuse it (right layer), not buried in one caller

## Coding Standards

- `declare(strict_types=1)` in all new PHP files
- Type declarations and return types on all methods (including `void`)
- Property visibility and initialization – all properties have types and visibility declared
- Early returns and guard clauses – reduce nesting
- camelCase variables, PascalCase classes, UPPER_SNAKE constants (unless the project overlay names an exception)
- Boolean vars/methods prefixed with is/has/does/should
- Modern language features used (enums, match, readonly, constructor promotion)
- New classes: suggest `final` unless something extends them (grep first); `final readonly` for value objects and DTOs. Check whether the toolchain enforces it (`grep -icE "final|readonly" rector.php ecs.php phpstan*.neon`) before calling it a violation, and frame it as an opportunity with a concrete payoff (an override that would silently change behaviour, state that cannot drift). Skip `readonly` on stateless classes – it buys nothing
- No vertical `=` alignment
- SQL in heredocs: left-align all keywords (SELECT, WHERE, AND, ORDER BY)
- Use the project's date format constants – never hardcode format strings the project already names
- Immutable date objects (`DateTimeImmutable` / `CarbonImmutable`), not `DateTime`
- Self-describing names, no magic numbers/strings

## Framework and Infrastructure

- The project's ORM / data-access layer used the way its docs describe
- N+1 queries prevented
- Parameterized queries only – no string concatenation in SQL
- Property defaults match DB column defaults exactly
- Cache invalidation when data changes
- Config system used for service configuration – not hardcoded values

## Security

- Parameterized SQL queries (no injection via string concat or raw SQL with user input)
- Output encoding for XSS prevention at the layer the project assigns it to – no double encoding
- Input validation at system boundaries – fail fast on invalid input
- No credentials hardcoded in services, controllers, or domain code
- Authorization checks on all endpoints – check at point of access, not just UI
- Entity-level access checks on every record the request names
- No sensitive data in logs (passwords, tokens, API keys, credit cards)
- No code execution functions with user input (eval, exec, shell_exec, system)
- CSRF protection on state-changing operations
- Password rules as the project defines them

## Error Handling

- No empty catch blocks – must log, transform, handle, or re-throw
- No silent failures – every error must be handled explicitly or propagated
- Catch only when handling, enriching, or transforming exceptions
- Domain-specific exceptions with context (not generic `\RuntimeException`)
- Exception chaining with `previous` parameter when wrapping
- Fail fast on invalid input at system boundaries – throw exceptions, not return null
- Error messages must not expose internals (stack traces, SQL, file paths) to users
- Log full error details server-side

## Tests

- Tests for background jobs, queue consumers, 3rd party integrations and complex logic
- Tests verify behavior, not implementation details
- Deterministic – same input always produces same output
- Readable test names communicating intent
- Excessive mocking is a design smell – refactor the code

### Mutation check for new tests

A green test proves nothing until it has failed once. For the tests the diff adds or changes, break the covered code by hand and see whether the tests notice.

1. **Scope.** Only tests the diff adds or changes. Only when the test runner can be used (the project overlay or `AGENTS.md` says how, for example in a container). Otherwise skip it and say so.
2. **Breaks.** Make 5–15 small breaks of the code those tests cover: invert a condition, change a constant or a boundary, drop a line or a call, swap a sort key, return early.
3. **Isolation.** Run the tests once per break, in a scratch copy of the MR ref (`git archive refs/mr/<N> | tar -x -C <scratch>`). Never in the work tree.
4. **Report** a table: break, caught or survived, and the reason for each survivor (fixture order hides a sort tiebreak, only the "direct" case is asserted, a retry count is never asserted). The fix for a survivor is a better fixture or assertion, posted in the test thread.
5. **Dead code is a separate case.** A redundant line (for example a no-op `array_values`) survives by nature. The finding is "remove it", not "add a test".

Later, a real mutation tool (Infection for PHP, Stryker for JS) can replace the hand-made breaks.

## Performance

- No N+1 queries – batch-load, don't query per row in a loop. Check whether a per-row read is actually cached before flagging it
- Pagination on list queries – no unbounded result sets
- Keyset pagination preferred over LIMIT/OFFSET for large datasets
- Proper caching for frequently accessed data
- Large datasets processed in chunks, not loaded all at once
- Memory-efficient processing in background jobs

## Observability

- All background processes (crons, queues, integrations) MUST be observable
- External API calls logged with request/response context
- Error logging in catch blocks through the project's logger
- No sensitive data in logs

## Comments

Every comment the diff adds is reviewed individually – strike it and ask whether a competent reader gets the code wrong without it. If no, flag it. Generated code makes this the highest-yield check in most diffs: it produces comment sprawl by default, and nothing downstream reads those comments back as context.

- **Restating the code** – `// increment the counter` above `$i++`. Cut
- **Justification prose** – why the decision was right, which alternative was rejected, what the evidence was. Belongs in the MR description / commit message, where it stays accurate. In source it goes stale at the first refactor and pads every future diff. Cut, and say where it should live instead
- **Rationale duplicated from the MR description** – a strong signal: if the paragraph is already in the MR, it does not need to be in the file too
- **Length** – a docblock over ~2 lines draws pushback; so does a 2-line inline comment where 1 does the job
- **What survives** – the single fact a reader cannot infer from the signature and surrounding lines. Usually an external constraint or a non-obvious invariant (e.g. "unselected values are sent explicitly because the vendor keeps attributes between sessions")
- **Structural doc tags are exempt** – `@package`, `@inheritDoc`, `@param`/`@return`, `@property-read` may feed a docs pipeline; never flag those as noise. The exemption covers the *tags*, not rationale prose in the description

**Two different remedies – pick by whether anything downstream consumes the comment.**

| What it is | Remedy |
|---|---|
| Inline comment (`//`, `/* */` in a method body) | **Cut it.** Nothing consumes it; if it isn't load-bearing it is pure cost |
| Class / public-method docblock that feeds a generated docs site | **Reword, don't remove.** Deleting it deletes a page section. Question the *need* and the *usefulness* of what it says, then tighten the wording |

For a docs-pipeline docblock the finding is "this paragraph is decision history – reword to the one-line invariant", never "drop the docblock". Move the rationale to the MR/commit **and leave a shorter description behind**. When unsure whether a block feeds a docs site, assume it does and suggest a rewrite.

## Documentation

- Docblocks on new public service/repository methods with complex types
- Interface implementations and parent method overrides: use `@inheritDoc`
- Architecture decisions documented as ADRs where the project keeps them
- `@uses` / `@used-by` for dynamically-called methods

## Data Design

- Correct storage technology for the data pattern
- Migrations: atomic (one logical change), no blocking operations on large tables
- Column options explicit: `null`, `signed`, `after`, `default`
- Never modify deployed migrations
- Migration timestamps: flag suspiciously round timestamps (e.g., `120000`, `100000`) – they risk collisions with other developers
- Natural composite PK when identity requires multiple fields – no artificial AUTO_INCREMENT

## Simplification

- No dead code, unreachable branches, commented-out code
- Guard clauses (early returns) instead of deep nesting
- Modern language patterns where applicable (match, null coalescing, constructor promotion)
- No unnecessary abstractions (interfaces with single impl and no testing need)
- No over-engineering for hypothetical future requirements (YAGNI)
