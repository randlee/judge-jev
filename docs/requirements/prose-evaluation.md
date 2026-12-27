# judge-jev Requirements - Prose Evaluation

**ID Range:** REQ-JEV-0201 through REQ-JEV-0215  
**Status:** Draft  
**Created:** 2026-11-07  
**Last Updated:** 2026-11-24  
**Owner:** Rand Lee  
**Version:** 0.3.0  

---

## Overview

judge-jev judges whether a location (prompt, skill, task template or code)
meets a Raptor-supplied REQ, NFR or ADR record. The CLI is defined in
`docs/cli.md`.

---

## REQ-JEV-0201: One record per check

**Status:** Draft  

### Requirement Statement

Definitions: A record is one requirement, non-functional requirement or
architecture decision record; these are its record kinds. A location is the
text judged against a record. A question set is the data file of questions
judge-jev sends to Jev about a location. `--profile` names a profile: a file
listing locations to check.

**MUST statements:**
- `judge-jev check` MUST take one of two argument forms: a single record
  with a location and a mode, or a `--profile`.
- In the single-record form, `judge-jev check` MUST take one record id,
  given with exactly one record-kind flag: `--req` (requirement), `--adr`
  (architecture decision record) or `--nfr` (non-functional requirement).
- In the single-record form, `judge-jev check` MUST take exactly one
  `--location`.
- In the single-record form, `judge-jev check` MUST take exactly one
  `--mode`.
- Each record kind MUST use its own question set.

### Rationale

A requirement, a decision and a non-functional requirement are each
violated in a different way.

### Success Criteria

**Acceptance Criteria:**
- [ ] The same location checked with `--req` and with `--adr` sends
  different question sets.

---

## REQ-JEV-0202: One record and one location per request

**Status:** Draft  

### Requirement Statement

Definitions: Jev is the judge model. A record is one requirement,
non-functional requirement or architecture decision record. A location is
the text judged against a record. A stream of single requests is a sequence
of Jev requests, one per pair.

**MUST statements:**
- Each Jev request MUST carry exactly one record.
- Each Jev request MUST carry exactly one location.
- A run over many pairs MUST send them as a stream of single requests.

### Rationale

Jev judges one record and location at a time; packing records into one
request hides which one failed. Batching is streaming single requests, which
the batch command already does.

### Success Criteria

**Acceptance Criteria:**
- [ ] A profile mapping one file to three records sends three requests.

---

## REQ-JEV-0203: Target modes

**Status:** Draft  

### Requirement Statement

Definitions: A mode (target mode) names what a location holds: `prompt`
(prompt text), `skill` (a skill file), `task` (a task template) or `code`
(source code). A location is the text judged against a record: a whole file
(`path`), a Markdown section (`path#Heading`) or a code symbol
(`path::Symbol`) (REQ-JEV-0207). sc-compose is the template renderer; in
strict mode it fails on any template variable the vars file does not set. A
vars file holds the values of a template's variables. An assignment is the
text a task template renders to. sc-agent is the agent tool whose Rust Jev
tool will replace judge-jev's Python Jev core (ADR-JEV-0007). Tree-sitter
grammars are the parsers that find a named symbol in source code.

**MUST statements:**
- judge-jev MUST support the target mode `prompt`.
- judge-jev MUST support the target mode `skill`.
- judge-jev MUST support the target mode `task`.
- judge-jev MUST support the target mode `code`.
- In `task` mode judge-jev MUST judge the raw template.
- In `task` mode judge-jev MUST judge an assignment rendered by sc-compose
  in strict mode from the vars file that `--vars` names, or, in a profile
  run, that the profile names.
- In `code` mode judge-jev MUST resolve the location with the tree-sitter
  grammars sc-agent defines.

**MUST NOT statements:**
- judge-jev MUST NOT define its own tree-sitter grammars.

### Rationale

The raw template shows which variables are substituted; a rendered
assignment shows what an agent actually receives. Strict rendering fails on
a missing variable instead of judging a half-rendered assignment. sc-agent
owns the grammars so every consumer selects code the same way.

### Success Criteria

**Acceptance Criteria:**
- [ ] A task template checked in `task` mode produces one result for the
  raw template and one for its rendered assignment.
- [ ] A vars file missing a template variable fails the render with the
  variable named.
- [ ] The repository contains no tree-sitter grammar definitions.

### Implementation Notes

`code` mode waits for sc-agent's tree-sitter grammars (ADR-JEV-0004).

---

## REQ-JEV-0204: Profiles map locations to records

**Status:** Draft  

### Requirement Statement

Definitions: TOML is Tom's Obvious Minimal Language, a configuration file
format. A profile is a TOML file listing locations, each with its mode and
the ids of the records that govern it. A location is the text judged against
a record: a whole file (`path`), a Markdown section (`path#Heading`) or a
code symbol (`path::Symbol`) (REQ-JEV-0207). A mode (target mode) names what
a location holds: `prompt` (prompt text), `skill` (a skill file), `task` (a
task template) or `code` (source code). A pair is one (record, location)
pair. A vars file holds the values of a task template's variables.

**MUST statements:**
- judge-jev MUST read a TOML profile listing locations, each with its
  mode, the record ids that govern it, and for `task` mode a vars file.
- `judge-jev check --profile <profile>` MUST check every listed pair.
- `judge-jev check --profile <profile>` MUST report each pair's verdict.
- `judge-jev check --profile <profile>` MUST aggregate the verdicts per
  record.
- `judge-jev check --profile <profile>` MUST aggregate the verdicts per
  location.

**MUST NOT statements:**
- A profile run MUST NOT judge a pair the profile does not list.

### Rationale

The profile states which records govern which locations, so a run checks
exactly those pairs. A record id carries its kind, so one profile holds
all kinds.

### Success Criteria

**Acceptance Criteria:**
- [ ] A run over a profile produces one result per (record, location)
  pair and none for unlisted pairs.
- [ ] The report states, per record, whether it is met at every listed
  location, and names the failing locations.

---

## REQ-JEV-0205: Question sets ship with the tool

**Status:** Draft  

### Requirement Statement

Definitions: A question set is the data file of questions judge-jev sends to
Jev for one record kind and target class. A quality decision tree is the
data file of questions that judges whether a record is well written. The
content digest of a file is its SHA-256. An override file is a file that
replaces the shipped question set or quality decision tree. A log entry is
one event a run writes.

**MUST statements:**
- judge-jev MUST ship one question set per combination of record kind and
  target class (agent text or code).
- judge-jev MUST ship one quality decision tree per record kind.
- Every shipped question and prompt text MUST be approved by Rand before
  it ships.
- Question sets MUST be data files shipped with the tool.
- Quality decision trees MUST be data files shipped with the tool.
- The released tool MUST accept, with `--questions <file>`, an override file
  for any question set.
- The released tool MUST accept an override file for any quality decision
  tree.
- Every result MUST carry the question-set id.
- Every result MUST carry the content digest of the file used.
- Every log entry MUST carry the question-set id.
- Every log entry MUST carry the content digest of the file used.

### Rationale

Rand: "I do not trust non-frontier agents to write prompts. I do not even
trust frontier agents to write them." The question sets are the tool's
system prompts. Getting them production-worthy means running thousands of
question variations against the released tool; a variation that needs a
code change cannot be run at that scale.

Because question sets and trees are data files, changing a question, a
tree branch or a wave needs no code change. An override file lets a
variation be tried by writing a file, never by changing or rebuilding code.
The question-set id and file digest on every result and log entry let
results from many variations of the same set be told apart and compared.

### Success Criteria

**Acceptance Criteria:**
- [ ] Each shipped question file names the approval that admitted its text.
- [ ] A result produced with an override names the override file and its
  digest.
- [ ] Two override files differing in one question produce results with
  different digests, run on the same released build.
- [ ] Adding a wave to a quality tree changes only the tree file.

---

## REQ-JEV-0206: One judgment per record and location

**Status:** Draft  

### Requirement Statement

Definitions: A judgment is one Jev verdict on one record at one location.

**MUST statements:**
- When a record is satisfied in more than one location (prompt, skill,
  agent, template or code), judge-jev MUST judge the record separately at
  each location.
- judge-jev MUST report one result per (record, location) pair.

**MUST NOT statements:**
- judge-jev MUST NOT combine a record's locations into one judgment.

### Rationale

Rand (2026-11-07): "from raptor config standpoint for judge-jev, we must
have single requirements mapped to multiple places in
prompts/skills/agents/code I would expect a separate jev query for each
location it is satisfied. We may be able to fan out a single jev call w/
<location> - <question-1-req-1> | <question-2-req-1> | <question-3-req-2>
| <question-4-req-2> | ... depending on how we can fit items in context"
Rand (2026-11-08): "batching is simply streaming of single requests."

### Success Criteria

**Acceptance Criteria:**
- [ ] A record mapped to three locations produces three results, one per
  location.
- [ ] A failure at one location is reported against that location only.

---

## REQ-JEV-0207: Location syntax

**Status:** Draft  

### Requirement Statement

Definitions: Raptor is the requirements tool. sc-agent is the agent tool.
Tree-sitter grammars are the parsers.

**MUST statements:**
- A location MUST take one of three forms: `path`, `path#Heading` or
  `path::Symbol`.
- A `path` location MUST select the whole file.
- A `path#Heading` location MUST select a Markdown section, from the
  heading to the next heading of the same or higher level.
- A `path::Symbol` location MUST select a code symbol resolved by
  sc-agent's tree-sitter grammars.
- Markdown sections MUST be parsed by the same rules Raptor uses for the
  same file.

**MUST NOT statements:**
- A location MUST NOT be a line range.

### Rationale

Line ranges drift on every edit; headings and symbols survive. One
Markdown parsing rule keeps judge-jev and Raptor agreeing on what a
section is.

### Success Criteria

**Acceptance Criteria:**
- [ ] `path#Heading` selects the same text Raptor attributes to that
  heading.
- [ ] A heading or symbol that does not resolve is a typed error naming the
  location.

### Implementation Notes

Open: which Raptor parser and heading rules judge-jev matches, and whether
paths in a profile are relative to the profile or to the repository root.

---

## REQ-JEV-0208: Dry run audits the composed request

**Status:** Proposed  

### Requirement Statement

Definitions: Jev is TypeSafe's hosted judge model: it answers each
multiple-choice question about a text with one choice and a confidence from
0 to 1. Raptor is the requirements tool that imports Markdown records
(ADR-JEV-0002). A dry run is a run with `--dry-run`: it composes every
request and sends none. The digest of a text is its SHA-256. A mode (target
mode) names what a location holds: `prompt` (prompt text), `skill` (a skill
file), `task` (a task template) or `code` (source code). A question set is
the data file of questions sent to Jev; its shipped id is the `id` of a set
shipped with the tool, its override path the file given with `--questions`.
A vars file holds the values of a task template's variables. A quality decision tree is the data file of
questions that judges whether a record is well written: waves of questions
(REQ-JEV-0101). The wave-1 request is the request for its first wave.

**MUST statements:**
- `judge-jev quality` MUST accept `--dry-run`.
- `judge-jev batch` MUST accept `--dry-run`.
- `judge-jev compare-definition` MUST accept `--dry-run`.
- `judge-jev drift` MUST accept `--dry-run`.
- A dry run MUST compose every request.
- A dry run MUST make no Jev call.
- Each dry-run entry MUST report the record id.
- Each dry-run entry MUST report the record's Raptor source.
- Each dry-run entry MUST report the resolved location as its path, section
  or symbol.
- Each dry-run entry MUST report the digest of the location's selected
  text.
- Each dry-run entry MUST report the mode.
- Each dry-run entry MUST report the question set as its shipped id or its
  override path.
- In `task` mode, each dry-run entry MUST report the vars file.
- In `task` mode, each dry-run entry MUST report the rendered text.
- Each dry-run entry MUST report the full composed request.
- For `quality`, the dry run MUST report the decision tree.
- For `quality`, the dry run MUST report the composed wave-1 request.
- For an unresolved requested record id, a dry run MUST return a typed error.
- For an unresolved location, a dry run MUST return a typed error.
- For a render failure, a dry run MUST return a typed error.
- A dry run MUST report its entries only in the result it prints on stdout.

**MUST NOT statements:**
- A dry run MUST NOT send a request through sc-agent's client.
- A dry run MUST NOT write a result envelope.
- A dry run MUST NOT write a row to the common result tables in the session
  database.

### Rationale

Owner-ruled trim from [PR #154](https://github.com/randlee/judge-jev/pull/154), pinned source 0f98cd19e104fb31ead4eaef9c3c085602dc9098: "REQ-JEV-0208: deleted "report the composed request's size in bytes". CAP." The remaining size-reporting obligation is deleted with the cap clauses.

Owner ruling ANC-004, Rand Lee, 2026-11-26 ([PR #153](https://github.com/randlee/judge-jev/pull/153), pinned source 5ec5c2e3f920c21247e8152c4bbefdf39f2130a4): "These limits are clearly over-specified. Input is limited by model context." Size-cap removal is Proposed here; implementation follows separately.

The caller must know the prompt will be built correctly before any text
leaves the machine. Owner ruling (2026-11-24, phase j): a dry run only
checks that its input composes into a valid request and shows that
request; it is never recorded as if it were a run. A `quality` dry run
stops at wave 1 because later waves depend on live answers.

A dry run sends no request through sc-agent's client, so it writes no
session-log row.

### Success Criteria

**Acceptance Criteria:**
- [ ] A dry run makes no network call and reports one entry per request a
  live run would send.
- [ ] A dry run writes no session-log row, no result envelope and no
  row in the common result tables.
- [ ] A dry run over a task location with a missing variable fails naming
  the variable.

---

## REQ-JEV-0209: Record quality command

**Status:** Draft  

### Requirement Statement

Definitions: A run is one invocation, identified by its `run_id`. A
record-kind flag is repeatable when one invocation may give it more than
once.

**MUST statements:**
- `judge-jev quality` MUST take one or more record ids.
- `judge-jev quality` MUST take each record id with one record-kind flag:
  `--req` (requirement), `--adr` (architecture decision record) or `--nfr`
  (non-functional requirement).
- Every record-kind flag of `judge-jev quality` (the flags the statement
  above lists) MUST be repeatable.
- `judge-jev quality` MUST judge each record with its kind's quality
  decision tree (REQ-JEV-0101).
- All records of one `judge-jev quality` invocation MUST be stored under
  one `run_id`.
- `judge-jev quality --no-cache` MUST send every request with
  `cache=False`.
- `judge-jev batch --repeat N` with N above 1 MUST send all repeats, in their
  original order, in one call with `cache=False`.

### Rationale

Quality and compliance are separate questions about separate inputs. One
run per invocation groups a measurement over many records. An intentional identical resend (a variance check, a repeat) would
otherwise be answered from sc-agent's cache (ADR-JEV-0001).

### Success Criteria

**Acceptance Criteria:**
- [ ] Every request `judge-jev quality --req <id>` sends carries only the
  record and questions from the REQ quality tree.

---

## REQ-JEV-0210: Validate command

**Status:** Proposed  

### Requirement Statement

Definitions: Jev is TypeSafe's hosted judge model: it answers each
multiple-choice question about a text with one choice and a confidence from
0 to 1. A Jev request is one call to it. The model for an input kind is the
model judge-jev validates that input with
(ADR-JEV-0005). A field path is the dotted path of keys and list indexes to
the refused field, such as `nodes.wave-1.questions.context.criteria`. An
answers file is a JSON file of Jev's answers, keyed by request, that
`--answers-file` gives judge-jev in place of a live call. Its envelope is
its outer structure: its keys and the type of each value.
`DECIDR.RESPONSE_INVALID` is the typed error code for an answer whose
questions, choices or probabilities do not match the request.

**MUST statements:**
- `judge-jev validate` MUST take one input file.
- `judge-jev validate` MUST take one input-kind flag with that file:
  `--tree` (quality tree), `--questions` (question set), `--answers`
  (answers file), `--index` (Raptor import index) or `--requests` (batch
  request stream).
- `judge-jev validate` MUST check the file with the model `judge-jev`
  applies to that input kind before its first Jev request (ADR-JEV-0005).
- Every refusal from `judge-jev validate` MUST name the field path.
- Every refusal from `judge-jev validate` MUST name the rule the field
  breaks.
- `judge-jev validate --answers` MUST apply the answers-file envelope that
  `--answers-file` applies before the first request.
- The answers-file envelope MUST require an object of string keys.
- The answers-file envelope MUST require each key's value to be an object.
- The answers-file envelope MUST reject a non-string `__error__` value.
- For an object containing `__error__`, the answers-file envelope MUST reject additional keys.

**MUST NOT statements:**
- `judge-jev validate` MUST NOT call Jev.

### Rationale

Owner ruling ANC-004, Rand Lee, 2026-11-26 ([PR #153](https://github.com/randlee/judge-jev/pull/153), pinned source 5ec5c2e3f920c21247e8152c4bbefdf39f2130a4): "These limits are clearly over-specified. Input is limited by model context." Size-cap removal is Proposed here; implementation follows separately.

A tree variation checked before a run costs nothing; one refused after a
paid call wastes it.

The answers file stands in for Jev's response, so what an answer holds
(its questions, choices and probabilities) is not part of the envelope; it
is checked after the send as `DECIDR.RESPONSE_INVALID`.

### Success Criteria

**Acceptance Criteria:**
- [ ] Every input the sweep tests refuse in `quality` is refused by
  `judge-jev validate` with the same field path.
- [ ] The shipped trees and question sets pass `judge-jev validate`.

---

## REQ-JEV-0211: A typed result for every input

**Status:** Proposed  

### Requirement Statement

Definitions: Jev is TypeSafe's hosted judge model: it answers each
multiple-choice question about a text with one choice and a confidence from
0 to 1. A Jev request is one call to it. A `judge-jev` command's result is
the JSON object it prints on success. A typed error is a JSON error object
with a stable `code` (such as `INPUT.MALFORMED`), a `message` and a
`suggested_action`. A tree is a quality decision tree file, a question set a
file of questions, an index a Raptor import index, a request stream the
request lines of the batch command. An input is a tree, question set,
index or request stream.

**MUST statements:**
- For every input, every `judge-jev` command MUST print exactly one JSON
  object.
- The JSON object a `judge-jev` command prints MUST be its result or a
  typed error.
- `judge-jev` MUST refuse an invalid tree before its first Jev request.
- `judge-jev` MUST refuse an invalid question set before its first Jev
  request.
- `judge-jev` MUST refuse an invalid index before its first Jev request.
- `judge-jev` MUST refuse an invalid request stream before its first Jev
  request.

### Rationale

Owner ruling ANC-004, Rand Lee, 2026-11-26 ([PR #153](https://github.com/randlee/judge-jev/pull/153), pinned source 5ec5c2e3f920c21247e8152c4bbefdf39f2130a4): "These limits are clearly over-specified. Input is limited by model context." Size-cap removal is Proposed here; implementation follows separately.

Rand Lee, 2026-11-08: "Crash is not acceptable for any input." A refusal
after a paid call wastes the call; a crash loses its answer.

### Success Criteria

**Acceptance Criteria:**
- [ ] The sweep tests (every field of a tree, index and answers file
  replaced by each of a fixed list of wrong values, deleted or given an
  extra key, and raw JSON no value expresses) produce no `SCRIPT.INTERNAL`
  and no refusal after a request is sent.
- [ ] Invalid UTF-8 on stdin is refused with `INPUT.MALFORMED`.

---

## REQ-JEV-0212: Targeted definitions

**Status:** Proposed  

### Requirement Statement

Definitions: A definition is attached to a record, or to a record and a
location. A request's state is the data it sends. A definition's digest is the SHA-256. A request's result record is
judge-jev's own record of that request's result; it carries the request's
`session_id`.

**MUST statements:**
- A definition MUST be attachable to a record alone, or to a record and
  one location under evaluation.
- A request about a record MUST carry, in its state next to the record, only
  the definitions attached to that record alone, plus those attached to
  that record and the request's location.
- A request with no matching definition MUST be identical to the request
  sent without definitions.
- Every request's result record MUST carry the digest of each definition
  the request carried.

### Rationale

Owner ruling ANC-004, Rand Lee, 2026-11-26 ([PR #153](https://github.com/randlee/judge-jev/pull/153), pinned source 5ec5c2e3f920c21247e8152c4bbefdf39f2130a4): "These limits are clearly over-specified. Input is limited by model context." Size-cap removal is Proposed here; implementation follows separately.

Rand Lee, 2026-11-08: "we can NOT write a single definition file and add it
to every prompt" when running over 1000 to 2000 records with 1 to 200
locations each. A record-only definition "makes the req/nfr/adr w/ confusing
term carry the definition w/ it for all jev calls"; a record-and-location
definition "would only be added to specific data (code/prompt/skill) which
requires clarification".

Owner ruling (2026-11-24, phase j): judge-jev writes no per-request log
event; the request itself is in sc-agent's session log under its
`session_id`, so the digests go in the request's result record.

### Success Criteria

**Acceptance Criteria:**
- [ ] With definitions linked to record A only, the requests for record B
  are byte-identical to a run without definitions.
- [ ] The requests for record A carry exactly A's definitions, and their
  result records list those definitions' digests.
- [ ] A definition attached to record A and location X is carried by A's
  request for X and by no other request about A.

---

## REQ-JEV-0213: A definition is kept only when it changes an answer

**Status:** Draft  

### Requirement Statement

Definitions: A definition is a term with its meaning, attached to a record
(ADR-JEV-0008); a candidate definition is one being tested. The comparison
is `judge-jev compare-definition`. The requests a candidate would reach are
the requests about the records it is attached to. An answer is Jev's choice
for one question, with its confidence from 0 to 1. The decision threshold is
0.6 unless `--threshold` sets it; a confidence at or above it decides.

**MUST statements:**
- `judge-jev` MUST provide a comparison of one or more candidate
  definitions.
- The comparison MUST run the requests the candidate definitions would
  reach with the candidates.
- The comparison MUST run the same requests without the candidates.
- The comparison MUST report each answer's choice with and without the
  candidates.
- The comparison MUST report each answer's confidence with and without the
  candidates.
- The comparison MUST report the candidates as material when an answer's
  choice flips or its confidence crosses the decision threshold, and as not
  material when every change stays on the same side of the threshold.
- The comparison MUST record the threshold it applied.

### Rationale

Rand Lee, 2026-11-08: "if adding the definition does not impact the scores
used in the rubric, they aren't necessary to add"; "Moving from 90->95
confidence doesn't matter. A change from 20%->50% would be material if
other changes get it over the threshold."

### Success Criteria

**Acceptance Criteria:**
- [ ] With fixture answers where the definition flips one answer, the
  comparison reports it as material.
- [ ] With fixture answers that are the same with and without the
  definition, the comparison reports it as not material.
- [ ] A confidence move from 0.90 to 0.95 on the same side of the threshold
  is not material. Two candidates that each move an answer part of the way,
  and together across the threshold, are material when compared together.

---

## REQ-JEV-0214: Question ids are unique within a scope

**Status:** Draft  

### Requirement Statement

Definitions: A question IRI (Internationalized Resource Identifier) is the
URN that names a question, such as `urn:judge-jev:question:req.term`. A tree
file is a Turtle file of quality decision trees. A consumer extension is a
tree file that a repository using judge-jev adds. `jj:id` is a question's
short id within its tree.

**MUST statements:**
- Every question IRI in one scope (by default the repository) MUST be
  declared in one tree file only, across judge-jev's trees and every
  consumer extension's.
- Every `jj:id` in judge-jev's trees and in every consumer extension's
  MUST be unique within its tree.

### Rationale

A question's identity is its IRI.

Rand Lee, 2026-11-08: "We would need to make sure all questions in
judge-jev AND in consumer extensions follow a naming policy for uniqueness
w/in that scope (repo is typical scope)."

### Success Criteria

**Acceptance Criteria:**
- [ ] A question IRI declared in two tree files of one scope is reported
  as an error naming both files; two questions of one tree with the same
  `jj:id` are an error.

---

## REQ-JEV-0215: Doctor command

**Status:** Draft  

### Requirement Statement

Definitions: Jev is TypeSafe's hosted judge model: it answers each
multiple-choice question about a text with one choice and a confidence from
0 to 1. A Jev request is one call to it. The scope is the trees and question
sets shipped with judge-jev, the tree and definitions files at the top level
of `.sc/judge-jev/`, and each path given to `judge-jev doctor`. A tree is a
quality decision tree file; a question set is a file of questions; a
definitions file is a `.definitions.ttl` file of definitions, each a term
with its meaning and the `source` file it comes from. A file's schema is the
model that checks its fields. The ontology's shapes are the SHACL (Shapes
Constraint Language) files in `assets/shapes/`; an edge is a link from one
node of a tree to another, and a cycle is a chain of edges that leads back
to its start. An attachment links a definition to a record, or to a record
and a location (a file, Markdown section or code symbol). The Raptor index
is the record file Raptor's import writes.

**MUST statements:**
- `judge-jev doctor` MUST validate every tree in the scope against its
  schema.
- `judge-jev doctor` MUST validate every question set in the scope against
  its schema.
- `judge-jev doctor` MUST validate every definitions file in the scope
  against its schema.
- `judge-jev doctor` MUST validate every file in the scope against the
  ontology's shapes, including edges and cycles.
- `judge-jev doctor` MUST report each validation failure as an error.
- `judge-jev doctor` MUST report a definition with no attachment as a
  warning.
- `judge-jev doctor` MUST report an attachment to a record the Raptor index
  does not hold as a warning.
- `judge-jev doctor` MUST report an attachment to a location that does not
  exist as a warning.
- `judge-jev doctor` MUST report a definition whose source does not exist
  as a warning.

**MUST NOT statements:**
- `judge-jev doctor` MUST NOT call Jev.
- A `judge-jev doctor` warning MUST NOT fail the command.

### Rationale

Rand Lee, 2026-11-08: "I would expect judge-jev doctor to report orphans/dead
links as warnings, it would also run schema validation and verify ontology
followed and no cycles."

### Success Criteria

**Acceptance Criteria:**
- [ ] A scope with one orphan definition exits 0 with one warning naming it.
- [ ] A scope with a tree that has a cycle exits non-zero with an error
  naming the cycle.
