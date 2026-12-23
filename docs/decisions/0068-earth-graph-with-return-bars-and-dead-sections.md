# 0068. Earth graph with return conductor bars, connection check, and dead sections behind open switches

- Status: Built 2026-12-23 on `claude/network-export-ui-improvements-29b8be`,
  requested by the owner after a review of [ADR 0067](0067-network-graphs-results-overlay-and-drawing-modes.md)
- Date: 2026-12-23
- Related: [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md),
  [ADR 0047](0047-earth-networks.md),
  [ADR 0048](0048-open-switching-devices-keep-the-pe.md)

## Context

- The earth graph of ADR 0067 D2 used the symbols and the tree of the power
  graph. A return conductor that is not connected at one end differed from a
  connected one in its caption only, sources were joined by dotted lines
  without a meaning, and an earth link was a symbol with two plain lines.
- The graph left out open switching devices. The return path model does not:
  their protective conductor runs through (ADR 0048).
- The export folder still had `graph.html`, the element graph of the old
  application: node numbers and references without more, drawn by a script from
  the internet.
- An open switch stopped the analysis with *Different voltage levels connected*.
  The section behind it has no source and no transformer, so its buses kept the
  415 V of a new bus. Only networks at another voltage were affected.

## Decision

### D1. A node has a phase bar and a return conductor bar

`reports/earthdiagram.py` places and draws the earth graph; it no longer shares
the layout of the power graph.

- Each node is two bars of the same length: phases above, return conductor (PE)
  below and thinner. Conductors are thinner than both bars.
  Each line is two conductors side by side, from bar to bar.
- The voltage level colours the phases only. Return conductors are green, the
  neutral of a source has its own dashed lead, earth links are orange, the earth
  is brown.
- An impedance is marked on the conductor that has it in the return path model.
  A line with return conductor data has one on the phase and one on the return
  conductor, each less the coupling between the two (Zcc - Zcs and Zss - Zcs), so
  together they are the fault loop that pandapower uses. Any other line is one
  loop between the phases of its nodes, so its impedance stands on the phase side.
  The tooltip has the loop, the coupling and the value with ground return.
- A return conductor that is not connected ends in a gap with a red cross at
  that end. A line without one has a grey dashed line with a crossed circle.
- An open device has a gap in the phases; its return conductor runs through.
- An earth network is drawn once, with one resistance and one earth symbol,
  because it is one point in the model. It stands beside the source whose
  neutral is on it, else below a node. The neutral and the return conductors of
  the nodes next to that source are joined to it by lines. A point further away
  ends in an arrow *to* the network, and the network has an arrow *to* that point.
- An earth link is a line where there is a way clear of symbols and captions,
  else an arrow with a name at both ends. Its impedance stands at one end only.
- A dot is a connection. Conductors that cross without a dot are not connected;
  where two lines cross, the one across has a gap; at a bar the line has it,
  as if it passed behind, so the bars stay whole.
  There are no hops.

The values are still those of the analysis and of the line sections that the
return path model solves.

In both graphs, a connection that closes a loop leaves the lower end of its
symbol and runs at right angles on a track of its own between two rows (before, a
curve in the power graph started where the supply of the symbol arrives, so it
seemed to pass the symbol by). The legends are in groups.

### D2. Connection check instead of the element graph

`graph.html` and the method `export.element_graph` are removed. The use of that
graph was to see whether everything is connected as intended, which both graph
pages now say in a list above the drawing (`reports/networkchecks.py`):

- power network: nodes without a supply, open devices, elements out of
  service, separate parts, supplies in parallel,
- earth network: return conductors connected at one end only or not at all,
  nodes without a return path, earth networks that nothing is connected to, that
  only a link reaches, or that several busbars share.

The list describes the connections. Limits stay with the rules check.

### D3. A dead section takes the voltage of the network next to it

A part of the network without a source or transformer takes the nominal voltage
of the part on the other side of the open switch or of the line out of service
(`PandaPowerModel._set_dead_zone_voltages`). A device between two parts that
each have a voltage of their own is still reported when the voltages differ.

The section has no supply, so it has no load flow or fault current results. Its
return conductors and electrodes count in the earth faults of the supplied part,
as before (ADR 0048).

## Consequences

- Sections can be switched off to study the rest of the network.
- No value of the baseline projects moves.
- The export folder has one file less.
