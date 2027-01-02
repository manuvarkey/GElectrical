# 4. Backend, MCP and persistence

*Current (2027-01-02, commit `3ffb97e` of `master`).* Part of the [code study](README.md).

**Slice:** the backend process, sessions, commands, undo, jobs, the MCP server and the `.gepro` file.
**Entry points:** `drawing.set_fields` (one change) in [`drawing.py:443`](../../modern/backend/services/drawing.py#L443) and `analysis.start` in [`analysis.py:207`](../../modern/backend/services/analysis.py#L207).
**Object we follow:** the command and the snapshot, and the `.gepro` file.

## 1. Class structure

### 1a. Runtime and session

```mermaid
classDiagram
    direction TB
    class Runtime {
        +sessions
        +jobs
        +submit(method, params)
        +dispatch(method, params)
        +start_job(session, kind, work)
    }
    class Method {
        +name
        +kind
        +func
        +label
    }
    class Context {
        +session
        +source
        +label
        +project
    }
    class Job {
        +id
        +revision
        +status
        +report()
    }
    class Session {
        +project
        +revision
        +analysis
        +execute(func, label)
        +undo()
        +redo()
    }
    class History {
        +undos
        +redos
        +push(entry)
    }
    class HistoryEntry {
        +label
        +before
        +after
        +source
    }
    class Snapshot {
        <<frozen>>
        +fields
        +sheets
        +designs
    }
    class SheetSnapshot {
        <<frozen>>
        +uid
        +elements
    }
    class AnalysisState {
        +revision
        +project
        +snapshot
        +elements
        +rules
    }
    class ProjectModel {
        +drawing_models
    }
    Runtime *-- Session
    Runtime *-- Job
    Runtime ..> Method : looks up
    Runtime ..> Context : makes
    Session *-- ProjectModel
    Session *-- History
    Session o-- AnalysisState
    History *-- HistoryEntry
    HistoryEntry o-- Snapshot
    Snapshot *-- SheetSnapshot
```

There are two working threads. The *owner thread* does all reads and writes of the open projects, one after the other. The *job thread* does long work on copies ([`runtime.py:99`](../../modern/backend/runtime.py#L99)).

### 1b. Doors into the backend, and the file

```mermaid
classDiagram
    direction TB
    class protocol {
        <<module>>
        +parse_request(line)
        +encode(message)
    }
    class Runtime {
        +dispatch()
        +run_on_owner()
    }
    class registry {
        <<module>>
        +METHODS
        +command(name)
        +query(name)
    }
    class McpServer {
        +start()
        +stop()
        +owner_call()
    }
    class Owner {
        +call(method, params)
    }
    class project {
        <<services>>
        +open_project(path)
        +save()
    }
    class ProjectModel {
        +set_model(document, pages)
    }
    class gepro {
        <<module>>
        +read_gepro(filename)
        +write_gepro(filename)
        +load_stored(project, document, pages)
    }
    class migrations {
        <<module>>
        +current_form(document, pages)
    }
    protocol ..> Runtime : desktop
    McpServer ..> Runtime : MCP
    McpServer ..> Owner : makes
    Owner ..> Runtime : dispatch
    Runtime ..> registry
    registry ..> project : calls
    project ..> gepro
    gepro ..> migrations : stored data
    gepro ..> ProjectModel : set_model
```

## 2. Execution flow

### 2a. One change, from the desktop or from MCP

```mermaid
sequenceDiagram
    autonumber
    participant A as App or MCP client
    participant R as Runtime
    participant S as Session
    participant F as set_fields
    participant D as document
    A->>R: drawing.set_fields (JSON to Python)
    Note over R: queue of the<br/>owner thread
    R->>S: execute(func, if_revision)
    S->>S: check_revision()<br/>#8203;
    alt revision too old
        S-->>A: STALE_REVISION
    else revision matches
        S->>F: set_fields(ctx, uids, values)
        F->>F: validate_field_value()<br/>#8203;
        F-->>S: uids
        S->>D: capture(project, previous)
        D-->>S: new Snapshot
        S->>D: diff(before, after)
        S->>S: history.push, revision + 1<br/>#8203;
        S-->>A: event changed
        S-->>A: result with the revision
    end
    Note over S,D: an error calls restore(before)
```

An MCP tool goes the same way: `transaction` puts all steps of one tool call into one `Session.execute`, with the source `mcp` ([`tools.py:769`](../../modern/backend/mcp/tools.py#L769)).

The label for the undo menu comes with the command: a fixed text, or one that the function sets when it knows more (`ctx.label`). The engine knows no undo ([ADR 0109](../decisions/0109-undo-by-snapshots-only.md)).

Undo puts the snapshot back with `restore` ([`session.py:224`](../../modern/backend/session.py#L224), [`document.py:235`](../../modern/backend/document.py#L235)).

### 2b. An analysis

```mermaid
sequenceDiagram
    autonumber
    participant A as App
    participant O as owner thread
    participant J as job thread
    participant E as engine
    A->>O: analysis.start(settings)
    O->>O: save settings as a command<br/>#8203;
    O->>J: start_job with the snapshot
    O-->>A: job id
    J->>J: new_project_from(snapshot)<br/>#8203;
    J->>E: run_analysis(copy)
    E-->>J: progress
    J-->>A: event progress
    E-->>J: results in the copy
    J->>J: _collect() to records<br/>#8203;
    J->>O: finish
    O->>O: session.analysis = state<br/>#8203;
    O-->>A: event changed (analysis)
    O-->>A: event job_finished
    A->>O: analysis.results
    O-->>A: records for elements and nodes
```

## 3. Data flow

| Step | File and function | Input, units | What happens | Output, units |
| --- | --- | --- | --- | --- |
| 1 | `serve` [`__main__.py:73`](../../modern/backend/__main__.py#L73), `parse_request` [`protocol.py:100`](../../modern/backend/protocol.py#L100) | One JSON line | Checks size, depth and form | method, params, session |
| 2 | `dispatch` [`runtime.py:194`](../../modern/backend/runtime.py#L194) | Method name and params | Finds the function; a command gets a transaction | Python call |
| 3 | `validate_field_value` [`common.py:164`](../../modern/backend/services/common.py#L164) | Value or number text, in the unit of the field (A, kA, kV, km) | Evaluates number text, checks lists and limits; no change of units | Value for the field |
| 4 | `capture` [`document.py:158`](../../modern/backend/document.py#L158) | Live project | Copies what has changed, and shares the rest with the last snapshot | `Snapshot`, frozen |
| 5 | `diff` [`document.py:308`](../../modern/backend/document.py#L308) | Two snapshots | Compares by uid | `[{'kind', 'uids'}]` |
| 6 | `new_project_from` [`document.py:296`](../../modern/backend/document.py#L296) | `Snapshot` | Makes a new project for a job | `ProjectModel` |
| 7 | `_collect` [`analysis.py:124`](../../modern/backend/services/analysis.py#L124), `result_fields` [`dto.py:167`](../../modern/backend/dto.py#L167) | `res_fields` of the copy | ekey to uid, field to record with caption and unit, NaN to null; no change of units | `{uid: [{'code', 'caption', 'unit', 'value'}]}` |
| 8 | `write_gepro` [`gepro.py:92`](../../gelectrical/persistence/gepro.py#L92) | Storage model | Temporary file, reads it back, keeps the old one as `.bak`, then replaces it | `.gepro`: a zip with `document.json` and one file for each page |
| 9 | `read_gepro` [`gepro.py:55`](../../gelectrical/persistence/gepro.py#L55) | `.gepro` | Checks the version | `document`, `pages` as stored |
| 10 | `current_form` [`migrations.py:92`](../../gelectrical/persistence/migrations.py#L92) | Stored data of any version | The one place with the versions and the order of the migrations | `document`, `pages` in the current form |
| 11 | `set_model` [`project.py:672`](../../gelectrical/model/project.py#L672) | Stored data in the current form | Makes the elements; knows no old data | `ProjectModel` |

## 4. Audit

Each observation of the first study (2027-01-01, commit `cbe9646`) is marked: **corrected**, **left on purpose** or **still open**. New ones are marked **new**.

- **Two sheets with the same number after a deletion (new, small, proven).** `remove_page` does not number the sheets again and does not write the cross references again: [`project.py:266`](../../gelectrical/model/project.py#L266). Only moving a sheet does both.
  *Example:* sheets 1, 2 and 3; delete sheet 2; add a sheet. The sheet numbers are now 1, 3 and 3. A cross reference that named sheets 2 and 3 still names both. Saving and opening again numbers the sheets 1, 2, 3, but the cross references keep the old text until a sheet is moved.
  *Effect:* wrong sheet numbers in the title blocks and at the cross references of a printed drawing. No result changes, as the connection goes by the name of the reference. The old program did the same. *Suggestion:* the two calls of `reorder_tab` ([`project.py:272`](../../gelectrical/model/project.py#L272)) in `remove_page` too.
- **The order of the fields of a command still matters in `drawing.set_fields` (known: backlog C198; proven again).** A cable set in one command to 1.5 mm² and to aluminium becomes 2.5 mm² without a message. In the other order the value is refused, with a message. The property panel sends one field at a time, so this meets the AI assistant. *Effect:* an assistant can report 1.5 mm² while the project has 2.5 mm². *Suggestion:* compare the stored values with the wanted ones at the end of the command, and refuse the command if they differ.
- **A typed curve setting can be lost: corrected.** `set_parameters` takes the parameters that change the structure first, and sets the dependent ones to their defaults only if the choice really changed: [`protection.py:484`](../../modern/backend/services/protection.py#L484).
- **One project object that two threads share: comment corrected, question still open.** The comment now says that both threads read `AnalysisState.project` ([`analysis.py:51`](../../modern/backend/services/analysis.py#L51)). A rules check or a report can still run on the job thread while the owner thread reads the same object, for example for the coordination view ([`protection.py:212`](../../modern/backend/services/protection.py#L212)), and both fill caches in it. I found no wrong value, as both work out the same. Nothing in the code says that this is safe.
- **Two undo systems: corrected** ([ADR 0109](../decisions/0109-undo-by-snapshots-only.md)). The engine has no undo code; undo restores snapshots only. `tests/services/test_undo_of_every_part.py` changes each stored part of a project, undoes and redoes it.
- **Leftover of GTK: corrected.** The start no longer blocks the import of `gi`.
- **One writer: confirmed.** `Session.execute` is called from four places: the dispatcher, the transaction of an MCP tool, `analysis.start` for its settings, and the end of the earth resistance calculation. All run on the owner thread.
- F6 and F16 of the [code structure audit](../audits/2027-01-01-code-structure.md), named here before: F6 is **corrected** (`current_form`). The repeated list of F16 is **left on purpose**, with the test named above.
