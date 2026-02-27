# ADSL - Agent Domain Specific Language — Specification Document
**Version:** 0.1 (Draft)
**Status:** Design Phase

---

## 1. Overview

AgentLang is a formally defined imperative programming language whose instructions are not executed by a compiler or interpreter, but by a pipeline of LLM agents. Each keyword or function in the language corresponds to a specific, independently invocable LLM agent. An orchestrator reads a program written in AgentLang and dispatches agents sequentially, managing state through a file-based scoping system.

The primary use case is: an LLM receives a problem written in natural language and produces a solution expressed as an AgentLang program. The orchestrator then executes that program.

---

## 2. Design Goals

- Turing completeness via the Böhm-Jacopini theorem (sequence, selection, iteration)
- Strict, verifiable contracts between agents via typed JSON schemas
- Purely functional agents: no side effects outside declared input/output files
- Full reproducibility: all state lives in files, enabling crash recovery and resumption
- Local model compatibility: no dependency on cloud APIs
- Debuggability: noisy fault propagation, file-based program counter

---

## 3. Architecture

```
problem.txt
    │
    ▼
[Compiler Agent]  ◄── agent_library.json + grammar.ebnf
    │
    ▼
program.al                (AgentLang source file)
    │
    ▼
[Linter / Validator]      (mechanical grammar checker)
    │
    ▼
[Orchestrator]            (dumb executor with retry logic)
    │
    ├── reads program counter from: scope/pc.json
    ├── manages scope via folder hierarchy
    └── dispatches one agent per instruction
            │
            ▼
        [Agent N]  ◄── input files from scope
            │
            └──► output files to scope
```

---

## 4. Computational Model

### 4.1 Böhm-Jacopini Primitives

AgentLang achieves Turing completeness with exactly three control flow constructs:

**Sequence** — instructions execute top to bottom, one at a time.

**Selection** — an `if/else` block whose branch condition is evaluated by a dedicated condition agent returning `{"result": true}` or `{"result": false}`.

**Iteration** — a `while` block whose condition is re-evaluated by a condition agent on each iteration.

No other control flow primitives are strictly required, though subroutines (named blocks) are supported as a structuring mechanism.

### 4.2 Execution Model

The orchestrator is a **dumb executor**: it reads the program sequentially, fires one agent per instruction, and advances the program counter. It does not replan, rewrite, or interpret. Error recovery is limited to retry with a hard cap.

One instruction = one agent invocation = one LLM call.

---

## 5. State Management

### 5.1 Files as Variables

All state is stored in files. There are no in-memory variables. Each file contains a JSON object conforming to the schema declared in `agent_library.json` for the agent that produced it.

### 5.2 Scoping via Folders

Scopes are represented as filesystem folders. The root scope is `scope/`. Each subroutine call creates a nested subfolder:

```
scope/
    varA.json
    varB.json
    pc.json              ← program counter
    call_0/              ← subroutine invocation 0
        local_x.json
        pc.json
        call_0/          ← nested recursive call
            ...
```

### 5.3 Program Counter

The program counter is stored as `pc.json` in the current scope folder. This enables crash recovery: the orchestrator can resume execution from the last completed instruction by reading this file on startup.

```json
{ "instruction_index": 7, "scope": "scope/call_0/" }
```

### 5.4 Each Instruction Has Its Own Execution Folder

Each instruction execution creates its own subfolder under the current scope. This provides a complete audit trail and enables forensic debugging.

```
scope/
    instr_000/
    instr_001/
    instr_002/
    ...
```

---

## 6. Agent Model

### 6.1 One Agent — One Function

There is a strict 1:1 mapping between a language keyword/function name and an agent. Agents are strongly typed: each has a declared input schema and output schema in `agent_library.json`.

### 6.2 Agent Interface Contract

Every agent:
- Receives one or more input files (paths declared explicitly in the instruction)
- Produces one or more output files (paths declared explicitly in the instruction)
- Is stateless: it reads only its declared inputs and writes only its declared outputs
- Returns structured JSON conforming to its declared output schema

### 6.3 Agent Library

`agent_library.json` is the central registry. It contains for each agent:

```json
{
  "agent_id": "string_concat",
  "description": "Concatenates two strings",
  "natural_language_aliases": ["join strings", "concatenate", "merge text"],
  "version": "1.0.0",
  "input_schema": {
    "a": { "type": "string" },
    "b": { "type": "string" }
  },
  "output_schema": {
    "result": { "type": "string" }
  }
}
```

The compiler agent receives `agent_library.json` as part of its context to map natural language problem steps to specific agent calls.

### 6.4 Condition Agents

Condition agents are a special class of agents that always return:

```json
{ "result": true | false }
```

The set of condition primitives is **hardwired** at language design time and covers:

- Numeric comparison: `eq`, `neq`, `lt`, `lte`, `gt`, `gte`
- String equality: `str_eq`, `str_neq`
- Boolean logic: `and`, `or`, `not`
- File checks: `file_exists`, `is_empty`, `is_null`

Any condition not expressible with these primitives requires a custom condition agent to be added to the library.

---

## 7. Language Syntax (Draft)

AgentLang uses a C/Python-inspired imperative syntax. All clause content (natural language arguments) is enclosed in quotes and treated as opaque by the parser.

### 7.1 Variable Declaration and Assignment

```c
var result_file = "scope/result.json"
```

### 7.2 Agent Call (Sequence)

```c
call agent_name(input: "scope/varA.json", "scope/varB.json") -> output: "scope/result.json"
```

### 7.3 Selection

```c
if call condition_agent(input: "scope/state.json") {
    call agent_a(input: "scope/state.json") -> output: "scope/out.json"
} else {
    call agent_b(input: "scope/state.json") -> output: "scope/out.json"
}
```

### 7.4 Iteration

```c
while call condition_agent(input: "scope/state.json") {
    call agent_body(input: "scope/state.json") -> output: "scope/state.json"
}
```

### 7.5 Subroutine Definition and Call

```c
sub process_item(input: "scope/item.json") -> "scope/processed.json" {
    call agent_x(input: "scope/item.json") -> output: "scope/tmp.json"
    call agent_y(input: "scope/tmp.json") -> output: "scope/processed.json"
}

call process_item(input: "scope/item.json") -> output: "scope/processed.json"
```

### 7.6 Exception / Error

```c
on_error: HALT | RETRY(max=3) | RAISE
```

---

## 8. Formal Grammar (W3C EBNF)

```ebnf
program         ::= WS? statement* EOF
statement       ::= (call_stmt | if_stmt | while_stmt | sub_def | var_decl | error_stmt) WS?

var_decl        ::= "var" WS identifier WS "=" WS string_literal
error_stmt      ::= "on_error:" WS ( "HALT" | "RAISE" | "RETRY(max=" [0-9]+ ")" )

sub_def         ::= "sub" WS identifier WS "(" WS input_list WS ")" WS "->" WS file_list WS "{" WS statement* "}"

if_stmt         ::= "if" WS condition_call WS "{" WS statement* "}" (WS "else" WS "{" WS statement* "}")?
while_stmt      ::= "while" WS condition_call WS "{" WS statement* "}"

call_stmt       ::= "call" WS agent_id WS "(" WS input_list WS ")" WS "->" WS "output:" WS file_list
condition_call  ::= "call" WS agent_id WS "(" WS input_list WS ")"

input_list      ::= ("input:" WS)? file_ref (WS "," WS file_ref)*
file_list       ::= file_ref (WS "," WS file_ref)*
file_ref        ::= string_literal

agent_id        ::= identifier
identifier      ::= [a-zA-Z_] [a-zA-Z0-9_]*
string_literal  ::= '"' [^"]* '"'

WS              ::= [ \t\r\n]+
EOF             ::= $
```

The grammar (defined in `grammar.ebnf`) is provided to the compiler agent as part of its system prompt. The parser/linter validates generated programs against this grammar before execution.

---

## 9. Orchestrator

### 9.1 Responsibilities

- Parse and validate the program file against the grammar
- Maintain and persist the program counter in `pc.json`
- Create scope folders per instruction and per subroutine call
- Dispatch agents with explicit input/output file paths
- Validate agent output against the declared JSON schema
- Apply retry policy on malformed output
- Propagate exceptions as noisy faults (log and halt)

### 9.2 Retry Policy

If an agent returns malformed JSON (failing schema validation):

1. The orchestrator retries up to `max_retries` times (configurable, default: 3)
2. Since agents are purely functional and input files are unchanged, retry is safe
3. If all retries fail, the orchestrator raises a noisy fault and halts
4. The program counter is preserved so execution can be resumed or inspected

### 9.3 Hard Limits

| Limit | Default | Rationale |
|---|---|---|
| Max loop iterations | 1000 | Prevent infinite loops |
| Max recursion depth | 64 | Prevent stack overflow (folder nesting) |
| Max retries per instruction | 3 | Bound cost on malformed outputs |

---

## 10. File System Agent Library

The initial standard library is built on top of the existing `JSON_fs` library (https://github.com/Pich78/JSON_fs), which provides file system interaction agents. This forms the foundation of the AgentLang runtime.

Additional MVP agents to define:

- Arithmetic: `add`, `subtract`, `multiply`, `divide`
- String: `concat`, `split`, `length`, `contains`
- List: `append`, `head`, `tail`, `map`, `filter`
- Control: all condition primitives (see §6.4)
- IO: `read_file`, `write_file`, `list_dir`
- Type: `parse_json`, `serialize_json`, `cast`

---

## 11. Compiler Agent

The compiler agent is responsible for translating a natural language problem description into a valid AgentLang program. It receives:

1. The formal grammar (`grammar.ebnf`)
2. The agent library (`agent_library.json`) including natural language aliases
3. The problem statement (natural language)

It produces a syntactically valid AgentLang program that is then passed to the linter before execution.

The compiler agent is the single highest-risk component: errors here produce programs that either fail at lint time (detectable) or produce wrong results at runtime (silent). Investing in a comprehensive linter is the primary mitigation.

---

## 12. Open and Unresolved Points

### 12.1 Dependency Graph vs. Pure Sequence

With multiple inputs and multiple outputs per instruction, output files from instruction N can fan out to multiple later instructions. A purely sequential list of instructions is insufficient to capture these dependencies explicitly. The program representation may need to encode a dependency graph. This affects both the syntax and the orchestrator's wiring logic.

**Status: Unresolved. Decision needed before finalizing syntax.**

### 12.2 Filesystem Scale at Runtime

Each instruction creates its own execution folder. A program with 100 instructions running a loop 100 times generates 10,000 folders. This becomes a filesystem management problem at scale.

**Status: Unresolved. A cleanup/archiving strategy is needed for long-running programs.**

### 12.3 Folder Path Length Limits

Deep recursion generates deeply nested folder paths. Operating systems impose path length limits (e.g., 260 characters on Windows, ~4096 on Linux). At max recursion depth of 64, paths may exceed OS limits depending on folder name length.

**Status: Partially resolved by the max recursion depth limit. Path naming convention needs to be designed to minimize path length.**

### 12.4 Compiler Agent Context Window

The compiler agent's prompt includes the grammar, the full agent library, and the problem statement. For a large library and a complex problem, this may exceed the context window of a local model.

**Status: Deferred. Mitigation options include: chunked library injection, library summarization, or a retrieval step that selects only relevant agents before compiling.**

### 12.5 Agent Library Versioning

If an agent's output schema changes, all existing programs that reference it break silently. A versioning mechanism is needed in `agent_library.json` and the orchestrator must match declared agent versions to installed agents.

**Status: Unresolved. Versioning strategy not yet defined.**

### 12.6 Parallelism

The current model is strictly sequential (one agent at a time). Many real-world tasks contain independent subtasks that could run concurrently. There is no `fork`/`join` or parallel execution construct.

**Status: Out of scope for v1. Flagged as a future extension point.**

### 12.7 Condition Agent Reliability

Even with JSON schema validation and retry logic, a local model may produce structurally valid but semantically wrong boolean results. A condition agent returning the wrong value silently corrupts control flow and is very hard to detect.

**Status: Partially mitigated by retry and noisy faults. No complete solution. Testing strategy for condition agents is needed.**

### 12.8 Resume vs. Full Restart on Exception

The program counter is persisted as a file, making resumption theoretically possible. However, a partially-written output file from a crashed agent may corrupt state. The orchestrator must detect and clean up partial writes before retrying or resuming.

**Status: Unresolved. Atomic write strategy for agent outputs needed (e.g., write to temp file, then rename).**

### 12.9 Subroutine Return Value Wiring

When a subroutine finishes, its output files need to be visible to the calling scope. The folder-per-scope model means the caller must explicitly reference the callee's output path, or the orchestrator must copy/link files back to the parent scope.

**Status: Unresolved. File promotion strategy from callee scope to caller scope not yet defined.**

### 12.10 Natural Language Inside Conditions

Conditions are hardwired primitives, which is correct for reliability. However, some conditions may be inherently semantic (e.g., "is this summary complete?"). These require a custom condition agent. The process for adding custom condition agents to the library is not yet defined.

**Status: Unresolved. Custom condition agent registration process needed.**

---

## 13. Non-Goals (v1)

- Parallel execution
- Type inference (all types are explicit)
- Compilation to any target other than the agent pipeline
- Cloud model support (local model only for now)
- Interactive debugging (post-mortem file inspection only)

---

## 14. Glossary

| Term | Definition |
|---|---|
| Agent | An LLM invocation with a fixed prompt template, typed inputs, and typed outputs |
| Orchestrator | The runtime that reads AgentLang programs and dispatches agents |
| Compiler Agent | The LLM agent that translates natural language problems into AgentLang programs |
| Scope | A filesystem folder representing a variable namespace |
| Program Counter | A JSON file tracking the current instruction index |
| Agent Library | The JSON registry of all available agents and their schemas |
| Condition Agent | A special agent that returns only `{"result": true/false}` |