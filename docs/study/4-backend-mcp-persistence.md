# 4. Backend, MCP and persistence

*Current (2027-01-01, commit `cbe9646`).* Part of the [code study](README.md).

**Slice:** the backend process, sessions, commands, undo, jobs, the MCP server and the `.gepro` file.
**Entry points:** `drawing.set_fields` (one change) in [`drawing.py:453`](../../modern/backend/services/drawing.py#L453) and `analysis.start` in [`analysis.py:207`](../../modern/backend/services/analysis.py#L207).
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
        +execute(func)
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
        +storage()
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

There are two working threads. The *owner thread* does all reads and writes of the open projects, one after the other. The *job thread* does long work on copies ([`runtime.py:98`](../../modern/backend/runtime.py#L98)).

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
    }
    class migrations {
        <<module>>
        +migrate_v0_to_v1()
        +migrate_v1_to_v2()
        +migrate_line_data()
    }
    protocol ..> Runtime : desktop
    McpServer ..> Runtime : MCP
    McpServer ..> Owner : makes
    Owner ..> Runtime : dispatch
    Runtime ..> registry
    registry ..> project : calls
    project ..> ProjectModel : set_model
    project ..> gepro
    ProjectModel ..> migrations : old files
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

An MCP tool goes the same way: `transaction` puts all steps of one tool call into one `Session.execute`, with the source `mcp` ([`tools.py:765`](../../modern/backend/mcp/tools.py#L765)).

Undo puts the snapshot back with `restore` ([`session.py:238`](../../modern/backend/session.py#L238), [`document.py:296`](../../modern/backend/document.py#L296)).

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
| 2 | `dispatch` [`runtime.py:193`](../../modern/backend/runtime.py#L193) | Method name and params | Finds the function; a command gets a transaction | Python call |
| 3 | `validate_field_value` [`common.py:149`](../../modern/backend/services/common.py#L149) | Value or number text, in the unit of the field (A, kA, kV, km) | Evaluates number text, checks lists and limits; no change of units | Value for the field |
| 4 | `capture` [`document.py:219`](../../modern/backend/document.py#L219) | Live project | Copies what has changed, and shares the rest with the last snapshot | `Snapshot`, frozen |
| 5 | `diff` [`document.py:369`](../../modern/backend/document.py#L369) | Two snapshots | Compares by uid | `[{'kind', 'uids'}]` |
| 6 | `new_project_from` [`document.py:357`](../../modern/backend/document.py#L357) | `Snapshot` | Makes a new project for a job | `ProjectModel` |
| 7 | `_collect` [`analysis.py:124`](../../modern/backend/services/analysis.py#L124), `result_fields` [`dto.py:167`](../../modern/backend/dto.py#L167) | `res_fields` of the copy | ekey to uid, field to record with caption and unit, NaN to null; no change of units | `{uid: [{'code', 'caption', 'unit', 'value'}]}` |
| 8 | `write_gepro` [`gepro.py:91`](../../gelectrical/persistence/gepro.py#L91) | Storage model | Temporary file, reads it back, keeps the old one as `.bak`, then replaces it | `.gepro`: a zip with `document.json` and one file for each page |
| 9 | `read_gepro` [`gepro.py:54`](../../gelectrical/persistence/gepro.py#L54) | `.gepro` | Checks the version | `document`, `pages` as stored |
| 10 | `set_model` [`project.py:782`](../../gelectrical/model/project.py#L782) | Stored data of any version | Runs the migrations on the stored data, then makes the elements | `ProjectModel` in the current form |

## 4. Audit

Known and not repeated here: F6 (parts of the loader are outside `persistence`) and F16 (the list of project parts is repeated) of the [code structure audit](../audits/2027-01-01-code-structure.md).

- **A typed curve setting can be lost (small, proven).** `protection.set_parameters` goes through the parameters in the order in which they arrive, and a parameter that changes the structure sets its dependent ones to their defaults: [`protection.py:483`](../../modern/backend/services/protection.py#L483). *Example:* the curve is I2T with Tr = 10 s. `{'curve_l': 'I2T', 'tr_i2t': 12}` gives 12 s; `{'tr_i2t': 10, 'curve_l': 'I2T'}` gives 16 s, the default. In the curve dialog this happens if the user types Tr, changes the curve type and then changes it back before *Apply*, because the dialog sends the values in the order of the first edit ([`CurveFieldDialog.vue:146`](../../modern/src/components/CurveFieldDialog.vue#L146)). *Effect:* the curve has another setting than the one typed, without a message. The dialog shows the new value after *Apply*.
- **A comment that is no longer true.** `AnalysisState.project` says *job thread only* ([`analysis.py:51`](../../modern/backend/services/analysis.py#L51)). The owner thread reads it in `analysis.overlay`, `drawing.scene` and `protection.study`, for example [`protection.py:213`](../../modern/backend/services/protection.py#L213). At the same time the job thread can run a rules check or make the report from the same object, and both fill caches in it. I found no wrong value from this, as both work out the same. But nothing in the code says that it is safe, and it is the only project object that two threads share.
- **Two undo systems, one of them without an effect in the app.** Every `@undoable` function has undo code after its `yield`. The app keeps only the labels (`RecordingStack`, [`document.py:29`](../../modern/backend/document.py#L29)) and restores snapshots ([ADR 0009](../decisions/0009-undo-transactions.md)). In the product the undo code never runs; only tests and `tools/baseline/` run it. *Effect:* errors in it do not show in the app. One example: `redocount` returns the length of the undo list ([`undo.py:93`](../../gelectrical/undo.py#L93)); only `tools/baseline/capture.py` calls it. `AGENTS.md` rule 4 still asks for `@undoable` in each engine change.
- **Leftover of GTK.** The start still blocks the import of `gi`: [`__main__.py:156`](../../modern/backend/__main__.py#L156). No effect.
- **One writer: confirmed.** All MCP writes go through `Session.execute` or `Runtime.dispatch`. I found no second path.
