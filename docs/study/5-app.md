# 5. App

*Current (2027-01-01, commit `cbe9646`).* Part of the [code study](README.md).

**Slice:** the Vue app in `modern/src`, the Rust bridge in `modern/src-tauri`, and the package EngineeringUI.
**Entry points:** the user presses *Analyse*; second, the user changes a value in the property panel.
**Object we follow:** the result field, from Python to the screen.

**One display fault is proven:** after a second analysis, result nodes are missing on other sheets. See the first point of [part 4](#4-audit).

## 1. Class structure

The app has few classes. Most state is in functions that return refs (*composables*). In the diagrams each such function is a box with the name of its module.

### 1a. From the window to the backend

```mermaid
classDiagram
    direction TB
    class useShell {
        <<composable>>
        +activeTab
        +notifications
    }
    class useWorkspace {
        <<composable>>
        +documents
        +analyse()
        +runAnalysis(values)
        +onEvent(event)
        +refresh(doc)
    }
    class useEditor {
        <<composable>>
        +tool
        +run(method, params)
        +setFields(uids, change)
    }
    class useProperties {
        <<composable>>
        +coordination
        +programSettings
    }
    class ProjectDocument {
        <<interface>>
        +state
        +scenes
        +selection
        +results
        +job
    }
    class BackendClient {
        +request(method)
        +command(session, method)
        +startAnalysis()
        +results()
    }
    class Transport {
        <<interface>>
        +request()
        +onEvent()
        +onExit()
    }
    class lib {
        <<Rust commands>>
        +backend_request()
        +backend_status()
    }
    class Sidecar {
        <<Rust>>
        +ensure_started()
        +request()
        +stop()
    }
    useShell *-- useWorkspace
    useShell *-- useEditor
    useShell *-- useProperties
    useEditor ..> useWorkspace
    useProperties ..> useEditor
    useWorkspace *-- ProjectDocument
    useWorkspace o-- BackendClient
    BackendClient o-- Transport
    Transport ..> lib : Tauri invoke
    lib ..> Sidecar
```

`Transport` has two forms. `createTauriTransport` is used in the app, and `createBridgeTransport` in a browser during development ([`transport.ts:28`](../../modern/src/services/transport.ts#L28), [`transport.ts:46`](../../modern/src/services/transport.ts#L46)).

### 1b. Inspector and EngineeringUI

```mermaid
classDiagram
    direction TB
    class useSelectionDetail {
        <<composable>>
        +element
        +values
        +results
        +node
    }
    class InspectorPanel {
        <<component>>
        +element
        +results
        +stale
    }
    class ResultsPanel {
        <<component>>
    }
    class format {
        <<module>>
        +formatResult(field)
        +resultSummary(field)
    }
    class ResultField {
        <<interface>>
        +code
        +caption
        +unit
        +value
        +decimal
    }
    class ElementDetail {
        <<interface>>
        +fields
        +field_schema
    }
    class EuiPropertyInspector {
        <<MIT package>>
        +fields
        +values
        +errors
    }
    class EuiFieldSchema {
        <<MIT package>>
        +code
        +type
        +unit
    }
    class EuiFieldChange {
        <<MIT package>>
        +code
        +value
    }
    useSelectionDetail ..> ElementDetail
    useSelectionDetail ..> ResultField
    InspectorPanel ..> useSelectionDetail : values by App
    InspectorPanel *-- EuiPropertyInspector
    InspectorPanel ..> format
    format ..> ResultField
    ResultsPanel ..> ResultField
    EuiPropertyInspector ..> EuiFieldSchema : shows
    EuiPropertyInspector ..> EuiFieldChange : emits
```

EngineeringUI gets a list of fields and values. It does not know where they come from.

## 2. Execution flow

### 2a. Analyse

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant W as useWorkspace
    participant T as Transport
    participant R as Rust Sidecar
    participant P as Python backend
    U->>W: analyse()
    W->>T: analysis.settings
    Note over W: the dialog opens
    U->>W: runAnalysis(values)
    W->>T: analysis.start
    T->>R: invoke backend_request
    R->>P: JSON line on stdin
    P-->>R: job id on stdout
    R-->>W: reply by request id
    P-->>R: progress
    R-->>W: backend-event, doc.job
    alt finished
        P-->>W: changed, then job_finished
        W->>W: refresh() twice<br/>#8203;
        W->>P: analysis.results, drawing.scene
        P-->>W: ResultField per uid
        W-->>U: inspector and result nodes
    else failed or cancelled
        P-->>W: job_finished with the error
        W-->>U: notice
    end
```

### 2b. Edit in the property panel

```mermaid
sequenceDiagram
    autonumber
    participant I as EuiPropertyInspector
    participant A as App
    participant E as useEditor
    participant P as Python backend
    participant W as useWorkspace
    I->>A: change {code, value}
    A->>E: setFields([uid], change)
    E->>P: drawing.set_fields, if_revision
    alt value refused
        P-->>E: VALIDATION_ERROR with the field
        E-->>I: message at the field
    else stale revision
        P-->>E: STALE_REVISION
        E->>W: refreshActive()
    else accepted
        P-->>W: event changed
        P-->>E: new revision
        W->>P: project.state, drawing.scene
        A->>P: drawing.element (new revision)
        P-->>I: fields and values
    end
```

The value goes to Python as the text that the user typed. Python evaluates, checks and limits it.

## 3. Data flow: one result

| Step | File and function | Input, units | What happens | Output, units |
| --- | --- | --- | --- | --- |
| 1 | `result_fields` [`dto.py:167`](../../modern/backend/dto.py#L167) | `res_fields`, for example `ikss_ka_3ph_max` in kA | Makes a record, in the order of the categories | `code`, `caption`, `unit`, `value`, `decimal` |
| 2 | `encode` [`protocol.py:154`](../../modern/backend/protocol.py#L154) | Records | One JSON line | Text on stdout |
| 3 | `read_stdout` [`sidecar.rs:260`](../../modern/src-tauri/src/sidecar.rs#L260) | JSON line | Finds the waiting request by its id; an event goes to the window | JSON value, unchanged |
| 4 | `results` [`backend.ts:197`](../../modern/src/services/backend.ts#L197) | Reply | Gives it the type | `AnalysisResults` |
| 5 | `loadResults` [`useWorkspace.ts:194`](../../modern/src/composables/useWorkspace.ts#L194) | `AnalysisResults` | Stores it with the document | `doc.results` |
| 6 | `useSelectionDetail` [`useSelectionDetail.ts:32`](../../modern/src/composables/useSelectionDetail.ts#L32) | Selected uid or node | Takes the records of the element or node | `ResultField[]` |
| 7 | `formatResult` [`format.ts:19`](../../modern/src/format.ts#L19) | Value, `decimal`, `unit` | Rounds to the decimals and adds the unit of Python; no conversion | Text, for example `12.35 kA` |
| 8 | `InspectorPanel` [`modern/src/components/InspectorPanel.vue`](../../modern/src/components/InspectorPanel.vue) | Records | Table with headings and tooltips; a note if the results are stale | Screen |

Units do not change in the app. One place moves values: the combined protection view refers currents to the voltage of its axis, with the voltages that Python sends ([`combined.ts:177`](../../modern/src/combined.ts#L177)). The drawing of an electrode layout uses 1000 drawing units for 1 m ([`plan.ts:27`](../../modern/src/earthing-design/plan.ts#L27)).

## 4. Audit

Known and not repeated here: F9 (the combined view is worked out in TypeScript and again in Python for the report) of the [code structure audit](../audits/2027-01-01-code-structure.md). The commands such as `poc_paths` in Rust look dead, but the check of the packaged app uses them; the audit says so too.

- **Result nodes missing on other sheets after a second analysis (display fault, proven).** When a job ends, the backend sends `changed` and directly after it `job_finished`. The app answers both with `refresh`. The first would clear the stored scenes of all sheets, but the second starts before the first is done and replaces it, and it reloads only the sheet that is shown: [`useWorkspace.ts:351`](../../modern/src/composables/useWorkspace.ts#L351), [`useWorkspace.ts:282`](../../modern/src/composables/useWorkspace.ts#L282). `showSheet` then takes the stored scene: [`useWorkspace.ts:548`](../../modern/src/composables/useWorkspace.ts#L548).
  *Example,* run in the real app in a browser with `tests/projects/cov_multisheet.gepro`: analyse, change a reference, look at sheet *Board*, go back to *Supply*, analyse again with the same settings, show *Board*. The sheet has no result nodes. The backend gives 8 for it. Without the look at *Board* before the run, all 8 are shown.
  *Effect:* the user cannot select the nodes on that sheet and may think that there are no results there. The values of the elements are right. The next edit repairs it. If the settings were changed in the dialog, the fault does not occur, as saving them clears the scenes first.
- **Everything is loaded twice after a job.** Same cause: state, and often results and overlays, are asked for two times. Effect: time only, more with a large project.
- **Codes repeated in TypeScript (small).** `useShell.ts` holds the codes of the reference elements and the texts that mean "not linked": [`useShell.ts:39`](../../modern/src/composables/useShell.ts#L39), [`useShell.ts:41`](../../modern/src/composables/useShell.ts#L41). Effect: a new reference element in Python would not open the link dialog until this list is changed too.
- **Engineering logic: nothing found.** Verdicts, limits, colours of states and margins come from Python. EngineeringUI imports nothing of the app and names no backend method.
