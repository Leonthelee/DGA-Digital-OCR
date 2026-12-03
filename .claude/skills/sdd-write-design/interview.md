# Interview guide for design specs

Read this file when you start interviewing. It holds the question bank and the phrasing patterns; `SKILL.md` holds the procedure.

## Principles
1. **Ask informed questions.** Use what the inputs already say. Never ask what an input answers clearly; confirm it only when confidence is low or a wrong answer is expensive (scopes, error behavior, data ownership, anything public).
2. **Four kinds of question**, each with its own pattern:

| Kind | When | Pattern |
|---|---|---|
| Confirm | The inputs say it, but it is ambiguous or high impact | "The input (`file §section`) says X. Is that still true?" Options: Yes / Changed (say how) / Not sure |
| Choose | Inputs contradict each other, or a rule conflicts with the input | List each version with its source; recommend one and say why |
| Fill | Nothing in the inputs covers it | Ask openly, with an example of the expected shape of the answer |
| Probe | A requirement exists but its edges are undefined | Ask what happens in the edge case (see the probes below) |

3. **Batch by topic**, at most 4 questions per round, easiest first. Use `AskUserQuestion` when there are options (put your recommendation first, label it, cite the source); use plain questions for free text.
4. **Always allow "not decided yet".** It becomes an open question in `dependencies.md`; do not push the owner to invent an answer.
5. **Write after every round.** Update the draft files with what was learned, so nothing is lost and the next round builds on it.
6. **Interview in the owner's language; write the files in English.**
7. **Read back before closing:** summarize the spec in 10 lines or fewer and ask for corrections.

## Question bank by topic
**Purpose and scope**
- Who uses this domain and for what process? What is explicitly out of scope? How will we know it works (acceptance in one sentence)?

**Resources and operations** (for each resource: plural English noun, general to particular)
- Who creates, reads, updates and deletes it? Which identifier does the business use (never a database id)?
- Does it have a validity period (`from`/`to`)? Can it be listed in bulk, exported, or changed asynchronously?

**Probes by operation type**
- *List:* default sort, filters people really use, maximum page size, what an empty result means, how fresh the data must be.
- *Get:* is "not found" different from "you may not see it" (404 vs 403)? Can a deleted or expired item still be read?
- *Create:* what makes a duplicate (409)? Which fields are required, and what are the valid ranges? Can a client safely retry?
- *Update, replace, patch:* which fields are immutable? What if two people edit at once? Is a history kept?
- *Delete:* soft or hard? What happens to things that reference it?
- *Action* (approve, cancel, resolve...): the preconditions, the resulting state, who may do it, and what cannot be undone.

**Requirements and edge cases** (for every requirement)
- Which numbers define "correct" (limits, volumes, latency)? What happens with empty, invalid, boundary, duplicated and concurrent input? Which time zone is meant (all times are stored and exposed in UTC; does the business rule need a local calendar, for example business days)?

**Model**
- Attributes with type, unit, nullability and allowed values; invariants that must always hold; how legacy names and codes map to canonical ones.

**Security**
- Which roles exist and which scope does each operation need (`<domain>.<resource>:<action>`)? Who may see what (citizen vs official, by territory)? When should a forbidden resource look like it does not exist? Is personal data involved, and must access be audited?

**Data sources**
- Which source, technology and access (read or write) for each piece of data? Who owns it? Legacy quirks: padded text, dates without time zone, magic values for "none", missing indexes. What should happen if the source is down: stale data, partial answer or an error?

**Errors**
- For each operation, every distinct cause of failure (not found, invalid input, conflict, precondition, dependency down). Each cause gets its own code; what should the person see?

**Dependencies and jobs**
- Data needed from other domains and whether they live in this repository. Scheduled work (window, frequency) or message-driven work (which events)?

**Local environment** (the `docker compose` stack to test the app; propose it from `data-sources.md`, then confirm)
- For each data source: is there an official image (Mongo, Redis, NATS...) or must it be a mock? Which data sources can never run locally, and what do tests use instead?
- Which seed data do tests need (cases, users, catalogs)? Which other domains or external systems must be stubbed, and with what canned responses?
- How is a test identity represented (citizen, official, territory scope) and which scopes does each test persona hold? Which host port (see `deployment.md`)?

**Non-functional**
- Expected load, latency and availability, data retention, privacy limits.

## Phrasing examples (translate them to the owner's language when you ask)
- Confirm: "`territory.md §11.3` says a basin can have only one valid SHAC at a time. Is that still true?"
- Choose: "The contract (`openapi.yaml`) uses `regionCode` and the spec (`finance.md §4`) uses `region`. Which is the correct public name? I recommend keeping `regionCode` because it is already published."
- Fill: "I cannot find who may cancel a payment. Which role, and under what conditions?"
- Probe: "What should happen when someone asks for page 50 of a list that has 30 items: an empty list or an error?"

## Read-back template
"This is what I understood: (1) purpose..., (2) resources and operations..., (3) key rules..., (4) security..., (5) data sources..., (6) main errors..., (7) what stays open... Should I correct anything before leaving it as a draft?" (in the owner's language)
