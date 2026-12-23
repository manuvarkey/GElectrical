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

- Each node is two bars: phases above, return conductor (PE) below. Each line
  is two conductors side by side, from bar to bar.
- The voltage level colours the phases only. Return conductors are green, the
  neutral of a source has its own dashed lead to its earth, earth links are
  orange, the soil is brown.
- Impedances are signs on the conductor they belong to: a box for a return
  conductor, a hexagon for an earth link, a resistor for an earth network.
- A return conductor that is not connected ends in a gap with a red cross at
  that end. A line without one has a grey dashed line with a crossed circle.
- An open device has a gap in the phases; its return conductor runs through.
- The earth networks stand below the network over a line for the remote earth.
  Each connection runs down in a column of its own, so conductors cross only at
  hops. A dot is a connection.

The values are still those of the analysis and of the line sections that the
return path model solves.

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
