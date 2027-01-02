# Features Overview

This section displays the various features available in GElectrical for the analysis/ documentation of electrical networks.

## Add/ edit daily load profiles
(load_profile)=

![Load profile editor](assets/images/load_profiles.png)

Daily load profiles are used in `Time series` power analysis to model variation of load/ power generation over the day. Load profiles are supported by all load elements and static generation elements. If a load profile is deleted, the elements that use it get the first profile of the list.

In each hour, the power of a load is *rated power × DF × profile*. So the value 1.0 of the profile decides what to enter. The library dialog shows this *basis* for each profile:

| Basis | 1.0 is | Enter |
| --- | --- | --- |
| Connected load | the connected load | the connected load, DF 1 |
| Design equipment load | the design load of the equipment, usually less than the sum of the nameplate ratings | the design load, DF 1 |
| Peak demand, marked *of peak* | the peak demand of a building or of many homes together | the maximum demand with DF 1, or the connected load with DF = maximum demand ÷ connected load |
| Running hours, marked *running hours* | fans run | fans only: the load of a chiller or air conditioner is not shown |
| Panel rating | the installed panel capacity (kWp) | the panel capacity |

The equipment library has ready load profiles in these categories:

- **NREL**: weekday schedules of the US DOE commercial reference buildings, with US working hours. The HVAC and exhaust profiles show when the fans run, not how much cooling load there is.
- **NREL Stock (US)**: homes, cooling and supermarket refrigeration from the simulated US building stock ([ComStock and ResStock](https://www.nrel.gov/buildings/end-use-load-profiles), 2025). They are means of many buildings, so they suit a feeder or transformer; one home has a sharper peak. Cooling is the mean of the hottest tenth of the weekdays, for hot-humid (Florida, Louisiana) and hot-dry (Arizona, Nevada) places; homes have one profile for both. The hours of cooking and lighting follow US habits.
- **ECSBC 2024**: weekday schedules of the Indian Energy Conservation and Sustainable Building Code 2024, Tables 12.12 to 12.35. These are the assumed values of the code, not measurements.
- **IIIT Delhi**: average term working day of buildings on one campus, from the [I-BLEND data set](https://doi.org/10.1038/sdata.2019.15), 2013 to 2017. The value 1.0 is the highest hour of the average day, so use these profiles with the maximum demand of the whole building, not with its connected load.
- **Solar**: output of fixed panels facing the equator, calculated from [NASA POWER](https://power.larc.nasa.gov/) satellite data of 2014 to 2023 and averaged over several cities. The output depends on the place. Use the *India* profiles (Indian Standard Time) in India, and *Tropical*, *Subtropical* or *Temperate* (solar time, noon when the sun is highest) as a first estimate elsewhere. Local cloud can matter more than the climate band. *Average day* is the mean of all days, *Clear day* the mean of the sunniest tenth of the days. The value 1.0 is the installed panel capacity (kWp), not the rating of the inverter. Single hours can be higher (0.82 to 0.94), so use a higher value for a worst case check of reverse power flow or voltage rise.
- **Miscellaneous**: hostel and external lighting.

## Protection coordination
(protection_coordination)=

![Protection coordination](assets/images/protection_coordination.png)

Protection coordination provides a convinient interface to view and edit parameters for acheiving protection coordination between elements. For using this module, select breakers/ fuses, lines, transformers, motors or node elements which are involved in the co-ordination problem and click on the toolbar button for this option in [project toolbar](project_toolbar) to view the protection coordination dialog window as given above.

The interface is divided into three sections which are indicated by the numbered markers in the above figure. These are described below.

1. This choice switches between the `Line protection` and `Ground protection` curves of the breakers, and the `Let-through I²t` and `Cut-off peak` graphs where an element has such data. `Separate` and `Combined` switch between these graphs and the combined view described below.
2. This view displays the time-current co-ordination curves for the selected elements. The various curves displayed are enumerated below.
    1. Breaker/ fuse time-current operation curves. Below the hatched portion, the device will not operate. Above the hatched portion, the device will operate. Inside the hatched portion, the device may or may not operate.
    2. Cable damage curve. The operating point should be below the damage curve to prevent damage to the cable.
    3. Motor/ transformer starting and damage curves. During motor/ tranformer starting, to prevent nuisance tripping, the protection curve should be above the starting curve. To prevent damage to the device, the operating point should be below the damage curve.
    4. Maximum disconnection time for automatic disconnection of supply.
    5. Maximum and minimum fault current values for the selected node elements.
3. This pane allows the modification of protection related parameters of the selected elements so as to acheive co-ordination between elements.

### Combined view

`Combined` shows the line protection curves, the let-through graphs and the result of each check in one view, on one current axis. Select one element and use `Protection path` on the `Analysis` tab to open it for that element with the devices above and below it, and the lines and transformers between them.

- The let-through I²t and cut-off peak graphs are shown by themselves when a check uses them. They can also be switched on and off.
- `Voltage` sets the voltage that all currents are referred to.
- The list of checks shows selectivity, protection of lines and transformers, and inrush and starting currents.
- Each bar below the graphs is one check over the fault current: a tick where it is met, a cross where it is not, a question mark where it is not proven. The grey parts are outside the check. A dark line on a selectivity bar marks the selectivity limit `Is`: up to it only the lower device trips. It is shown where `Is` is below the largest fault. A thin line between two parts with the same sign is where another method decides, for example where the maker's selectivity table takes over from the trip curves. Point at a bar for details; the method is given in brackets where it is not the comparison of the trip curves.
- Select a check to see its smallest and largest fault current (`Ik min`, `Ik max`) and the selectivity limit (`Is`) on the axis. The tint shows the bar on the graph that decides it.
- Click a name in the legend to hide or show its curves.
- Run the analysis first: the checks need the fault currents. After a change of a curve or a rating in this view the checks follow with the same fault currents. After any other change, run the analysis again.
- `Ground` (shown when a selected device has a ground release or is an RCD) checks the selectivity for earth faults. It shows the ground and the line curves of the devices, and compares the first one of each to act, over the earth fault currents after the lower device. After an analysis the same result is listed with the device as `Selectivity L-G`, and `Both may trip L-G` gives the earth fault currents at which the upstream device may trip too. *Not proven* means that the curves overlap only below 0.1 s and there is neither a selectivity table of the maker nor let-through data to decide.

### Protection coordination in the report

The PDF report has a section `Protection coordination`. It has a figure for each protection device with the devices, lines, transformers and motors below it, like the `Combined` view, and a table with the result of each check and the reason. Two options are in the report settings:

- `Earth fault figures`: a second figure where a ground release or an RCD takes part.
- `All final circuits`: also the devices that protect only lines and have no failed check. Without it the report only names them, and says which of them have a line that could not be checked.

## Run analysis
(run_analysis)=

```{figure} assets/images/run_analysis.png
:align: center
:width: 500px
```

This module allows various analysis functions to be run for simulating the behaviour of the electrical network at various conditions. Results of the analysis will be displayed in the results tab of the right pane for each element. The report and the other files are made on the `Report` tab, see [Report](report). The various options available are listed below.

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - Slno.
  - Option
  - Description
* - 1
  - Run diagnostics
  - Runs diagnostics on the electrical scheme to identify common issues that may affect simulations.
* - 2
  - Unbalanced (three-phase) power flow
  - Calculates each phase, so unbalanced and single-phase elements can be used. With some elements it is not possible, see [Single-phase circuits](single_phase_circuits). The program then runs the balanced power flow, and a message names the elements.

    Used without this option too when a circuit has one or two phases, see [Single-phase circuits](single_phase_circuits).
* - 3
  - Run power flow
  - Runs power flow for the network. The type of power flow to be run will be decided by the option given by the user.
* - 4
  - Run symmetric short circuit calculation
  - Run symmetric short circuit calculation as per IEC-60909.
* - 5
  - Run line to ground short circuit calculation
  - Run line to ground short circuit calculation as per IEC-60909.
    - Generators: enter the zero sequence reactance `X0` from the data sheet; the default is only typical. For generators that run in parallel with one neutral contactor closed, set the neutral earthing of that generator to `Solid` or `Impedance` and of the others to `Isolated`.
    - Generators, smallest fault: the fault current of a generator falls after the first moments. Enter `Ik lowest`, the lowest point of the short circuit curve in the data sheet of the alternator, as a multiple of the rated current. It holds only for a set with excitation support (PMG or auxiliary winding). The smallest faults are calculated with it, for three phase, L-L and earth faults, and the largest ones with the first current (`Xdss`). Left at 0 (not known), the rules that need the smallest fault (L-06, L-09, P-01, P-02, E-14, E-15, E-17 and E-22) are *Not checked* where only such generators feed the fault, unless they fail already. Beside a grid, a generator without this value does not count in the smallest fault.
    - `Ik sustained` is the current that the data sheet states for a lasting short circuit, and `X2` the negative sequence reactance. The library has both where the sheet of the alternator gives them. `Ik lowest` is not in the library, because the sheets show it only as a curve.
    - The equipment library has Cummins and Kirloskar DG sets, and Stamford alternators for sets of other makers. For an alternator, keep `Sn` as loaded, because `Xdss` and `X0` are per unit of it, and set `P` to the rating of the DG set.
* - 6
  - Power flow method
  - This option selects the type of powerflow analysis to be run. These are described below.
```

Types of power flow analysis options available are described below.

1. **Power flow**:\
This is a regular power flow analysis. The diversity factors (`DF`) specified for the `Bus Bar` elements are negleted. The `Load Profiles` specified for load and static generation elements are also negleted.
2. **Power flow with diversity**:\
This is a regular power flow analysis but considering diversity factors specified for the `Bus Bar` elements. The upstream power flow at each `Bus Bar` element with diversity factor (`DF`) is reduced by the selected factor. This is internally achived by adding phantom static generation elements at `Bus Bar` elements to inject the difference in power flow to be reduced. The `Load Profiles` specified for load and static generation elements are negleted. If a load below the busbar is also supplied another way, as in a ring or with sources in parallel, the factor of the busbar is not used, and a message names the busbar.
3. **Time series**:\
This is a time series power flow analysis with power flow solutions obtained for each hour of the day. Each of the individual power flow analysis is performed similar to the first option but by adjusting the various loads and static generation elements according to the `Load Profiles` selected for these elements.

### On-load tap changers

A transformer with *OLTC provided ?* moves its tap in a balanced power flow, also with diversity, until the voltage of the side that it supplies is near the nominal one. The result *Tap position* shows where it ends, with its limits, for example *-3 (limits -8 to 8)*. If the tap is at a limit and the voltage is still too far off, a message says so with the voltage. In an unbalanced power flow and in a time series the tap stays at the set position. A message names these transformers.

The diagnostics warn if the set position of a transformer is outside its limits.

### Networks supplied by generators

A part of the network without a grid in service is supplied by its generators, for example a diesel generator set used as backup:

* The largest generator in service holds the voltage, at its set value `Vm`.
* All generators there share active and reactive power by their rated power `Sn`, as sets that run in parallel do. Their set power `P` has no effect.
* Solar inverters (*Static Generator*) give their set power, but cannot hold the voltage. A part with only these has no load flow results, and a message says so. Their fault current is not calculated, so the rules that need one are *Not checked* there. Beside a grid or generator, P-03 names the inverters whose current is not included.
* A device or line that is fed from both sides (two sets on one board, transformers in parallel, a ring) is checked for each side with the current that flows from there. The worse result counts. How the smallest fault current divides between the sides is not known, so the rules that need it can fail there, and else are *Not checked*.
* A part that no grid or generator feeds, for example behind an open switch, has no load flow results either. Its elements and nodes show why, and the rules that need these results (L-02, L-03, L-07, T-01, V-01 and V-11) are *Not checked*. The same goes for a line out of service that leads to such a part. There is no fault current there either, so the rules that need one or the breaker above (L-04, L-05, L-06, L-08, L-09, T-02, T-03, P-01, P-02, P-03, V-02, V-03, V-04, E-10, E-13, E-17 and E-18) are *Not checked* too, never passed or failed. The voltages of an earth fault on the high voltage side (E-15 and E-22) are checked in such a part only if a high voltage side with a supply belongs to it, as the protective conductor brings the voltage also behind an open switch. The parts with a supply are calculated as usual. This is for the present switch position: close the switch, or select the other source, to check that part. Two parts of the check are still made: for a line out of service the overload part of L-04 where the breaker above is known, and P-03 for an open breaker whose load side has a supply. Where there is a supply and the fault current is 0 or too small, the rules still fail.

Beside a grid a generator gives its set power `P` and holds its set voltage. Rules V-09 and V-10 check the load of each generator.

This is for the balanced power flow. In an unbalanced one, a part of the network with a generator in service has no results. The short circuit calculation does not depend on it. How the fault current of generators falls is described at step 5 of the analysis options above.

## Single-phase circuits
(single_phase_circuits)=

A line, breaker, fuse, switch or contactor has the input *Circuit phases*. Set it where a circuit with one or two phases starts, usually at the breaker with one or two poles.

- **Inherit** (default): the phases of the circuit above. Without a setting above, the circuit has all three phases.
- **A, B, C**: one phase and neutral.
- **A-B, B-C, C-A**: two phases.
- **ABC**: three phases.

Everything below follows, down to the loads. A changeover switch passes on the phases of the way it is set to. The output of a three-phase transformer has three phases again. A circuit can only lose phases on its way down.

*Phase* of a single-phase load, motor or static generator is one of:

- **As circuit** (default of new elements): the phases of its circuit.
- **A, B, C**: between that phase and neutral.
- **A-B, B-C, C-A**: between two phases.

A load set to *As circuit* on a three-phase circuit has no phase yet. Rule V-05 then fails: choose the phase of the load, or the *Circuit phases* above it.

**Power flow.** A circuit with one or two phases needs the unbalanced power flow, so the program uses it even if the option is off, and says so in the diagnostics. The loading of the line, its losses and the voltage drop are then those of the phases that the circuit has. The voltage drop is measured between phase and neutral, or between the two phases.

**Single-phase transformer** (`1ph Transformer`). For isolating transformers of medical locations and transformers of control circuits, with two windings.

- *Phase* says between which conductors the primary is, as for a load: *As circuit*, one phase and neutral, or two phases. Enter the rated voltage of the primary to match, for example 230 V or 400 V.
- The secondary is a circuit of its own with two wires. The results show *Circuit phases*: *Two wires*. Loads there use *As circuit*. Three-phase loads do not fit, and rule V-05 says so.
- *Earthing system* and *Earthing of one pole* say whether one pole is earthed (*Solid*) or none (*Isolated*, IT).
- *Load from database* has medical isolating transformers with the data of the maker.

The power flow gives the loading and losses of the transformer, and voltages, currents and losses behind it. The voltage drop counts from its terminals. The short circuit gives the fault between the two poles (*Isc (Pole to pole)*) and, with one pole earthed, the fault to earth. In an IT system the first fault and the second fault are calculated as for other IT systems. For the first fault enter the capacitance to earth. A residual current device above the transformer does not detect a fault behind it.

The program does not check the limits of IEC 60364-7-710 for medical locations. Rules T-02 and T-03 are *Not checked* for this transformer, as no damage and inrush curves are available. A circuit is not calculated, with the reason in the diagnostics, if it has several single-phase transformers or another supply, or if its transformer is behind another single-phase transformer.

**Neutral and protective conductor in the unbalanced power flow.** Up to 1 kV the results also show the current in the neutral (*IN*) and in the protective conductor (*I PE*) of each line, the voltage between neutral and protective conductor (*U N-PE*) and the voltage of the protective conductor to earth (*U PE*) at each node. If neutral and protective conductor are connected at one place only, all of the unbalanced current flows in the neutral. If they are connected at a second place (*N and PE joined here* at a busbar, or two transformers with a cable between their boards), a part of it flows in the protective conductor. If no neutral reaches loads connected from phase to neutral, or no solution is found, the part of the network supplied together with them has no power flow results. The diagnostics say why, and the rules that need these results are listed as *Not checked*.

The unbalanced power flow cannot be used with impedances, inductances, Ward and XWard equivalents, 3-winding transformers, some transformer vector groups (such as Yyn), a load without a phase, or circuits whose phases do not fit. With circuits of one or two phases, generators prevent it too. The program then uses the balanced power flow, says why, and shows no loading, losses or voltage drop for the circuits with one or two phases. The rules that need these values are listed as *Not checked*.

**Short circuit.** A circuit with one phase shows the line to earth fault (L-G) and the fault between phase and neutral (L-N). A circuit with two phases shows L-G and the fault between them. Breaking capacity, selectivity and let-through checks use the largest fault that can occur on the circuit. Close to a transformer this can be L-N.

**Disconnection.** The time limits protect against electric shock, so they are for faults to earth (L-G) only: rules P-01 and P-02, and the *Disconnection time*. L-N and L-L must be cleared before the conductors overheat, which rule L-09 checks. With a neutral smaller than the phase conductor, L-N is often the smaller current, and the neutral withstands less. An RCCB does not see these faults, so the breaker or fuse above must clear them. *Ik min* is the smallest of all faults that can occur.

A fault between two phases is treated in the same way, on circuits with two and with three phases. The earth fault release or the residual current part of a device clears L-G only. The overcurrent release also trips on L-G, and the release that trips first counts, for example the instantaneous trip of an RCBO for a large earth fault. The fault between phases must be cleared by the overcurrent release, that of the breaker or fuse above in the case of an RCCB.

**Fault between phase and neutral.** *Isc (L-N, max)* and *Isc (L-N, min)* are shown up to 1 kV wherever there is a neutral. In an IT system set *Neutral distributed* at the source. The fault is not a fault to earth, so touch voltages and the earthing checks do not use it. The program shows no value, and the checks are listed as *Not checked*, where the data is not enough:

- R0n and X0n of a line are not above its R and X.
- N and PE of a line both connect two sources, and the *Return conductor distance D* is 0. Enter D, or choose *Neutral (PEN)* if it is one conductor.

**N and PE joined at a board.** Set *N and PE joined here* at the busbar if the board has such a joint in addition to the one at the source. An earth fault then also returns through the neutral, so its current is higher. The distance between N and PE of a cable is not part of the cable data. The program takes it as the distance between phase and PE.

**Projects of earlier versions** keep their results. Where a project has single-phase loads but no *Circuit phases*, the balanced power flow divides these loads over the three phases, so the current and voltage drop of their circuits are too low. A warning names the loads. Set *Circuit phases* at the start of these circuits to correct this.

## Report
(report)=

The `Report` tab shows the project report as pages, with the report settings beside it: cover page, paper, fonts, sections, tables and columns, drawings and the results printed on them. A change of the settings is stored with the project and shows in the preview after a moment; `Undo` takes it back.

When the project changes after an analysis, the last preview stays under a note that the results have changed. The report can be exported again after the next `Run analysis`.

Each file has its own button:

- `Export report`: the report as a PDF file. `Report HTML`: the report as one web page.
- `Power graph` and `Earth graph`: web pages with a graph of the network, its data and a connection check.
- `Network JSON`: the calculated network as a pandapower file.
- `Drawing PDF` and `Print`: also on the `Home` tab. They work without an analysis.
- `Export all`: every file above, in one folder.

## Results on the drawing
(results_overlay)=

*Results* on the *Analysis* and *View* tabs shows one result of the last analysis on the drawing. Choose the result in the panel: voltage drop, loading, losses, short circuit levels, breaking capacity, selectivity, disconnection time, earth potential rise, fault voltage, overvoltage, or the results of the rules check.

- Where the result has a limit, each value is shown as within the limit, above 80 % of the limit, or over the limit. The panel names the limit.
- Where there is no limit, the values are shown in five steps from light to dark.
- The list has the values that need attention first. Click one to find it on the drawing.
- After a change to the project, run the analysis again to see the values.

## Network graphs
(network_graphs)=

*Network graph* and *Earth graph* on the *Analysis* tab save the calculated network as a web page. The first shows the power network with its main values and the calculation tables. The second shows the earth network: the protective conductors, the neutral points and the earths, with their impedances. A conductor that is not connected ends in a red cross. A list above each graph names what stands out, such as nodes without a supply or without an earth. Point at an item to see its data; click it to keep all of its data open, and press Esc to close it.

## Earthing and earth fault current
(earthing_fault_current)=

**Earth electrode resistance RA** (`Bus Bar`, *Earth electrode resistance RA*): resistance of the earth electrode at the busbar; 0 means no electrode or not known. It is used for the TT check RA x IΔn ≤ UL and the IT first-fault check RA x Id ≤ UL (IEC 60364-4-41 411.5.3, 411.6.2). At the busbar of a source (transformer LV side) the value is the source electrode RB.

**Source electrode resistance RB** (`External Grid`): resistance of the earth electrode of the source neutral of a utility supply; 0 means solidly earthed. If the busbar the grid connects to also has an electrode, the two act in parallel.

**Line to ground fault current at LV**: where the cables have a protective conductor back to the source (PE, PEN or armour, set by *CPE Conductor*), most of the fault current returns through it, and the earth electrodes on the way carry only a small part. Where a cable has no protective conductor (*CPE Conductor* *None*), the current returns through earth, through the electrode RA of the installation and the source electrode RB in series. With parallel cables, each cable is taken to have its own protective conductor. Meshed networks and parallel sources are calculated as they are, with the earth electrodes of all busbars of the LV network. At MV, 3 x RA of the nearest electrode is added to the zero sequence impedance of the downstream nodes.

**Bus trunking protective conductor**: with its outside *Width W* and *Height H* (mm) entered, bus trunking gets the *Return conductor* choice of cables. Connected at both ends, the fault current returns on the protective conductor (enclosure, PE bar or both, as *Rpe* and *Xp-pe* give it) and partly through the ground, so the protective conductor's own voltage drop raises the earth of the boards it feeds. Not connected, or connected at one end only, the current returns through earth. With W or H at 0 (not known), the protective conductor counts as connected at both ends with no current through the ground, as before.

**Neutral as protective conductor (TN-C)** (`Line`, `Bus Trunking`): set *CPE Conductor* to *Neutral (PEN)*. The earth fault current then returns through the neutral: R0n and X0n of a line, Rn and Xn of bus trunking. Rule E-21 checks that the system is TN-C. The least cross section of a PEN conductor is not checked for these two types, because the section of their neutral is not entered.

**Line data** (`Line`): *Temperature of R values* is the conductor temperature at which R, R0n and R0g are given; catalogues usually give R at 90 °C for XLPE cables. Load flow uses the values as entered; short-circuit calculations convert them to 20 °C (IEC 60909-0). A new line starts with the data of a 3x185 sq.mm aluminium XLPE armoured 11 kV cable laid in ground (from the library). Library items also set the conductor, insulation, temperatures and zero-sequence capacitance. Lines in files from earlier versions keep their values; a line that still holds an IS 7098-2 (A2XFY) library cable with the earlier, too low armour return is corrected when the file is opened.

**Laying method of library cables** (`LV Cable (IEC)`): the library names the laying methods that suit a cable (*laying_methods*, the usual one first). If the cable is laid in another way, it gets the first one: B1 for insulated wires in conduit, F in trefoil for single-core cables, and D2 for multi-core cables (D1 for aluminium up to 10 mm², as the tables have no rating in D2). A method that suits the cable stays as you chose it. Check the laying method after you load a cable from the library, because the current rating depends on it.

**Multicore armoured cable** (`Line (Custom Geometry)`, *UG cable - 3 phase multicore with armour*): the capacitance is worked out per core between the conductor and its screen, from *Screen mean diameter* and the *Insulation*; the insulation also sets the armour temperatures of its short-circuit rating.

**Earth resistivity**: the project value (*Project Settings* → *Earthing* → *Earth resistivity*) is used for the earth return of all lines. Each line except bus trunking can have its own *Earth resistivity*, the soil along its route; when it is not 0, it is used for that line instead of the project value. Files from version 1.1 keep the value stored on each *Line (Custom Geometry)*.

**Earthing system** (`External Grid`, generators, transformers, `Bus Bar`): a place has the earthing system of the source that supplies it in the present switch position, up to the next transformer. *TN-C-S* or *TT* set on a busbar replaces it for all that is supplied through this busbar. Two supplies with an open coupler between them keep their own systems. A part without a supply, for example behind an open switch, shows the system of a supply beside it. If sources with different systems are connected to each other, rule E-02 fails. A source out of service does not count beside one in service, nor does its insulation monitor.

**Circuit type** (circuit breakers and fuses): sets the disconnection time limit of the circuit the device protects (IEC 60364-4-41 Table 41.1). With *Auto*, a circuit that supplies loads directly (no circuit breaker or fuse downstream) is a final circuit. An RCCB downstream does not count, as it gives no overcurrent protection. Final circuits up to 63 A with socket outlets, or up to 32 A with fixed equipment only, get the Table 41.1 time, and all other circuits the distribution circuit time. The rated current is that of the circuit breaker or fuse, or of an RCCB in the circuit if that is lower. Another value overrides this for all lines and loads of the circuit; set on an RCCB, for those below it.

A device in front of a transformer does not count for the circuit behind it, and neither does a circuit type set on that device. Without a breaker, fuse or RCCB behind the transformer the rated current is not known, and the circuit gets the distribution circuit time. This is too long for a small circuit, for example a 110 V control circuit that is protected only in front of its transformer. The text beside the limit says so. Draw the breaker or fuse behind the transformer to get the right limit.

**Supply type** (loads): *Socket outlets* gives the Table 41.1 time up to 63 A, and a 30 mA RCD is expected up to 32 A (IEC 60364-4-41 411.3.3); *Fixed equipment* gives the Table 41.1 time up to 32 A.

**Additional leakage capacitance (IT)**: capacitance to earth of the IT system, all three phases together, that the cable data does not include, for example EMC/RFI filters of drives, UPS and electronic equipment, motor windings, and cables without capacitance data. It is added to the capacitance of the lines of the IT zone for the first-fault current Id.

## Earthing design
(earthing_design)=

The *Design* tab works out the resistance of earth networks from their electrodes, and the touch and step voltages on the site. *Home* or *Analysis* returns to the single-line diagram.

1. Add a layout (*Layouts* on the left). A layout is one site plan, for earths that affect each other through the soil. Draw it to scale, with the real distances between them, because the network analysis uses the effect of these earths on each other. Draw unrelated earths in separate layouts. In *Properties*, check the soil resistivity (the project value, or a measured value of this site) and the limits to use. *Area around the layout* sets how far the calculation goes beyond the electrodes and outlines. The ribbon switches between layouts.

   *Soil measurements…* takes the readings of a four-pin test (Wenner). Type them, or copy the rows in a spreadsheet and paste them in a cell of the table. The program finds the two soil layers whose curve is closest to the readings and shows how far each is from the curve (+: above it). The last row of the table is always empty for the next reading, and *Add row* goes to it; the bin removes a row. The question mark in the title bar explains the test and the result. *Date and condition of the soil*, for example "March, dry", is printed in the report: readings in wet soil can make the earth look better than in the dry season. Readings with *Use* off are grey and locked: they are kept but do not count; the box in the heading switches all of them. Different soils can fit the same readings, mainly if the curve still rises or falls at the largest spacing, so measure to spacings larger than the size of the earth where you can. *Use these layers* sets the soil of the layout to *Two layers* with these values; *Close* leaves the soil as it is.
2. *Add an earth network*: choose the earth networks of the project that are on this site. *Earth networks* opens the list of the project, where new ones can be added. In a layout the resistance is calculated, so it can no longer be typed there.
3. Click an earth network on the left to make it the active one, then place its electrodes: *Rod or pipe*, *Plate*, *Strip* (click each point, *Enter* to finish) and *Mesh*. Points snap to the grid, which is 0.1 m when zoomed in. Exact values can be typed in *Properties*.
4. Draw buildings, equipment and fences. Click the first point again to close a shape or a fence. Outlines are thin lines with a faint hatching and the symbol of their kind; a fence is a line with marks for its posts. Metal connected to an earth network is drawn in the colour of that network. *Plain outlines* draws them as thin lines only, and is on by itself while a voltage or the current density is shown. In *Connected to*, choose the earth network that equipment or a fence is connected to: the touch voltage is worked out within 1 m of it. A fence or equipment without one is checked as *isolated metal*, which takes the average voltage of the ground along it. This is an estimate for metal that is connected over its whole length and stands on the ground at regular distances, about 5 % low to 15 % high in our comparisons. If the result is close to the limit, give the fence its own earth network and draw its posts as rods. Draw a fence with insulated sections as one fence for each section. Electrical equipment must be earthed, so the program warns if it is isolated. *Not metal* leaves an outline out of the check. *Area to check* marks another area where the touch voltage matters.
5. *Calculate*. The *Results* panel on the drawing lists the resistance of each earth network. It can be moved by its header. Select an electrode, an outline or an earth network to see its own results on the *Results* tab, such as the transfer resistance: the voltage that 1 A in one network causes in the other one. The resistances go to the project as one step that can be undone. If the network analysis was run before, the program asks whether to run it again, because its fault currents depend on the resistances. When the layout is changed later, calculate it again: until then the network analysis uses the old resistance and shows a warning.
6. Enter the earth currents in the *Properties* of the layout, or run the network analysis with *Line-to-ground short circuit* and choose a fault there or in the *Results* panel. The worst fault is first in the list: the one with the highest voltage against the voltage permissible for its duration. The limits are for the time in which the protection clears the chosen fault. To use another time, set *Fault duration from* to *Value entered here*. A negative current flows from the soil back into the earth network.
7. *Surface potential*, *Touch voltage* and *Step voltage* show the values on the plan. Red is above the limit. The highest value on the map is information only: whether a limit is kept is said by *Checks*. There the touch voltage of the outlines is checked, with the worst one by name, and the highest step voltage. The step voltage takes some seconds and follows by itself after each calculation. IS 3043 gives no limit for it, so the value is shown without a verdict there. *Steps* sets the number of colours, and *Contour lines* and *Grid* can be switched off. *3D view* shows the electrodes below the ground and the voltage above it. Drag to turn it, also to look from below, drag with the right button to move it, and use *Ctrl* and the wheel to zoom. The pointer reads the voltage, and the current that an electrode leads into the soil. *Current density* opens the 3D view with the pieces that the electrodes are divided into, in the colours of their current density; the colours are in the *Results* panel. Thin strips and rods are drawn wider than they are, so that they can be seen. The highest touch voltage of a selected outline is on the *Results* tab, also without the touch voltage map; the *Checks* of the *Results* panel compare the outlines and the current density with their limits. *Along a line* shows the surface potential, touch and step voltage along a line that you draw on the plan with two clicks, in a window that can be resized, moved by its title bar and exported to PDF. The plan stays usable while the window is open; *Along a line* again draws a new line in its place. Named lines mark the electrodes and fences along it, and shading with dashed ends the buildings, equipment and areas. *Keep for the report* keeps the line in the layout under a name: it is listed under *Lines* in the left panel, and the report prints its chart with the same places. A click selects an electrode or outline, to change it in *Properties*.
8. The *Results* panel also checks the *current density*: the current of each electrode divided by its surface in the soil. With two soil layers each layer is checked against its own limit; a part shorter than 1 m is checked together with the part next to it, up to 1 m. With backfill or concrete the metal is checked too, with the resistivity of the material. *Current density limit* in the *Properties* of the layout sets the standard. Above the limit of IS 3043 or ENA EREC S34 the soil dries out during the fault, and the resistance rises. IEEE 142 allows about five times as much in soil, but only prevents steam at the rods: the soil can still dry out. A fault that no protection clears has a limit of 40 A/m². Use more or larger electrodes, or a protection that clears the fault faster. The limit is for the average of an electrode; a few elements near its ends may be higher. The check is for the chosen fault. The panel names another fault if its current density is worse.

The report has a section for each layout, with the plan, the electrodes, the resistances, the current density and the voltages.

**Limits of the calculation**: the soil is uniform or has two level layers, and all parts of an earth network are at the same voltage. The network analysis uses the transfer resistances between the earth networks of one layout. Networks in different layouts are taken as independent of each other, so draw earths that are close together in one layout. IS 3043 / IEC 61936-1 gives a limit for the touch voltage only. The voltage shown is that without a person, which is higher than the voltage across the body, so the comparison is on the safe side.

## Run electrical rules check
(elec_rules_check)=

This module checks the scheme for violations of common wiring rules like loading limits, protection coordination between elements, automatic disconnection of supply etc. The supported rules are described in detail below. 

Powerflow and shortcircuit (symmetric and line to ground) analysis functions should be run before running this module. Results of the rules check will be displayed in the messages tab of the right pane.

Each rule has an ID by group: L lines, T transformers, P protection and selectivity, V voltage and loads, E earthing. A result shows the ID and the rule, the clause of the standard on its own line where there is one, then the elements. Each group can be switched off under `Project Settings` -> `Rules Check` -> `Rule Groups`; its rules are then not run.

### Rules for Lines 

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - L-02
  - Line loading % < 100%
  - Checks whether lines are loaded within the permissible limit.
* - L-03
  - Line loss % < limit
  - Checks whether the maximum line loss (as a percentage of power transmitted) is within the limit specified in `Project Settings` -> `Rules Check`.
* - L-04
  - Line protection by upstream breaker
  - Checks whether all lines are protected satifactorily by upstream breaker/ fuse elements. An RCCB has no overcurrent protection, so the breaker or fuse above it counts, here and in the rules for transformers and motors. The rule has two parts, and the message names the part that fails, with its values. *Overload* (IEC 60364-4-43 433.1): the rated current of the breaker or fuse, or the overload setting Ir of an adjustable breaker, is not above the current rating Iz of the line, and the current that is sure to trip it (I2) is not above 1.45 Iz. *Short circuit* (434.5.2): the breaker or fuse clears each fault before the phase conductors get too hot. The operating curve is compared with the damage curve from the smallest to the largest fault on the line, faults to earth included. The largest fault is the one at the origin (upstream node) of the line. The smallest one is that of all nodes that the line feeds, up to the next breaker, fuse or transformer. A device that is slower than the damage curve only at currents that no fault has does not fail. Where a generator can feed the line alone, all currents from 1.45 Iz up are checked, because the fault current of a generator falls while the fault lasts. This includes generators that are out of service or behind an open breaker. The smallest calculated fault counts again where one generator is the only possible source and its `Ik lowest` is entered. A changeover switch keeps the lines on its other way apart. Where the device clears the largest fault within half a cycle (0.01 s) and has let-through data, its let-through energy I²t is compared with k²S². A breaker that takes longer does not limit the current, so its operating curve counts. If it takes less than 0.1 s, the DC part of the fault current heats the conductors too, and is added (factor m of IEC 60909-0). The message then gives the clearing time and the time with the DC part. The rule is *Not checked* where a smallest or largest fault, the short-time current rating of the line or the let-through energy is not known. The message then says that the overload protection is sufficient. A device without overload protection, such as a motor breaker with a magnetic release only, fails the overload part. The program cannot be told that another device protects against overload.
* - P-01
  - Automatic disconnection of line within the permitted time
  - Checks whether the upstream breaker or fuse disconnects the smallest earth fault (L-G) in the circuit within the *Disconnection time limit* of the line. The rule does not apply where the devices are not meant to clear an earth fault, for example at the first fault of an IT system.
* - L-05
  - Protective conductor withstands the maximum earth fault at the line origin (let-through I²t)
  - Checks whether the CPE (Circuit Protective Earthing) conductors of lines are adequetly sized to carry the maximum earth fault current, at the origin (upstream node) of the line. Let-through data and the DC part of the fault current count as in L-04.
* - L-06
  - Protective conductor withstands the minimum earth fault at the far end (longest clearing time)
  - Checks the CPE conductors for the minimum earth fault current at the far end (downstream node) of the line, where the clearing time is longest (IEC 60364-5-54 §543.1.2). The DC part of the fault current counts as in L-04.
* - L-08
  - Bus trunking peak withstand current > Peak fault current
  - Checks whether the rated peak withstand current `Ipk` of bus trunking is at least the peak short-circuit current `ip` at its origin (IEC 61439-6).
* - L-09
  - Short circuits (L-L, L-N) are cleared before the line conductors overheat
  - Checks the smallest faults between live conductors, at the far end of the line, where the breaker or fuse takes longest. Up to 5 s the conductors withstand a current for t = (k S / I)². Longer times are read from the damage curve of the line. For L-N the size of the neutral counts if it is smaller than the phase conductors. All L-N faults up to the largest one at the origin of the line are then checked as well, with the let-through energy of the device where it has this data. The DC part of the fault current counts as in L-04. The smallest fault must be large enough to trip the breaker or fuse surely, for example 1.45 times the rated current of an MCB. The rule fails below that, even if the conductors could carry the current, because a short circuit must not stay on. The message then gives both currents. Up to 1.45 times the current rating of the conductors the fault has to be cleared within 1 hour, the time with which the damage curve of the line starts. This is on the safe side: an MCB or fuse above 63 A may take longer by its standard, and can then fail L-09 with a fault just above the limit of the overload protection. L-04 checks the phase conductors for all faults from 1.45 times their current rating up. Below that only this rule checks that a short circuit is cleared. A line can fail both, for example with a breaker that is too large. The rule is *Not checked* where the neutral is not known. A line without a breaker or fuse above fails L-04 and is not listed again here.
* - L-07
  - Neutral current < Neutral conductor rating
  - For IEC cables with a neutral conductor, when the power flow is run unbalanced (always needed for a circuit with one phase): checks the neutral current, combining the power-flow neutral current and the 3rd-harmonic current (3 × the 3rd-harmonic phase current, root-sum-square), against the current rating of the neutral conductor (IEC 60364-4-43 §431.2.3). In a time series the two currents of the same hour are combined, and the hour with the largest value counts.
```

L-04, L-05, L-06 and L-09 need the short-time current rating (1 s) of the conductors. Many lines of the library have none. The rules are then *Not checked* and name it. Enter the value from the data sheet of the cable.

### Rules for Transformers

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - T-01
  - Transformer loading % < 100%
  - Checks whether tranformers are loaded within the permissible limit.
* - T-02
  - Transformer protection by upstream breaker
  - Checks whether transformers are protected satifactorily by upstream breaker/ fuse elements. A transformer is considered as protected if the damage curve of the transformer is lying above the breaker operating curve upto the available value of fault current. A fault of one phase on the LV side (L-G or L-N, the larger one) is checked too. Behind a Dyn transformer the device on the HV side sees only 58 % of its current, so it takes longer to trip. *Not checked* for single-phase transformers, as T-03.
* - T-03
  - Transformer inrush current coordination with upstream breaker
  - Checks whether the upstream breaker/ fuse element of tranformers do not operate during transformer startup. This is considered satisfied if the starting curve of the transformer is lying below the breaker operating curve.
```

### Rules for Motors

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - V-02
  - Motor protection by upstream breaker
  - Checks whether motors are protected satifactorily by upstream breaker/ fuse elements. A motor is considered as protected if the damage curve of the motor is lying above the breaker operating curve upto the available value of fault current.
* - V-03
  - Motor inrush current coordination with upstream breaker
  - Checks whether the upstream breaker/ fuse element of motors do not operate during motor startup. This is considered satisfied if the starting curve of the motor is lying below the breaker operating curve.
```

### Rules for Breakers

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - P-03
  - Device breaking capacity > Maximum fault current
  - Checks that the breaking capacity of each breaker, fuse or contactor is above the largest fault current (three phase or line to earth) on its load side. If it is fed from both sides, the larger of the two currents that can flow through it counts.
* - P-04
  - Selectivity with upstream device
  - Checks the selectivity of each breaker or fuse with the nearest protection device above it. Fails when the trip curves overlap at 0.1 s or more. The selectivity limit Is is shown in the results; where it is below the largest fault after the device, the warning *Partial selectivity with upstream device* lists the device. Above the instantaneous trip of the upstream device, Is is the value of the maker's selectivity table where there is one for the pair (Legrand DPX3 160 and 250 above DX3 10 kA), else it uses the let-through data of the curve files where they have it. A table is used for devices loaded from the library, with the pickup currents of the upstream device at their largest setting. Load the library item again for a device of an older project. A device without a trip curve is passed over, so the result is that with the next device above that has one.
* - P-06
  - Breakers, fuses and overload relays without a usable trip curve
  - Warning that lists devices whose trip curve was not entered or has an error. All checks pass over such a device and use the next device above that has a trip curve. If there is none, the checks fail. An earth fault release that is missing is not listed, as a breaker does not need one.
```

### Rules for Loads

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - P-02
  - Automatic disconnection of load within the permitted time
  - Checks whether the automatic disconnection of loads are acheived by upstream breakers within the time limit specified in `Project Settings` -> `Rules Check`.
* - V-01
  - Voltage drop % < limit
  - Checks whether the maximum voltage drop at the load is within the limit specified in `Project Settings` -> `Rules Check`. The voltage drop is measured from the origin of the voltage level (the LV terminals of the feeding transformer, or the grid or generator bus), as a percentage of the nominal system voltage (IS 732 Annex Y, IEC 60364-5-52 §525). For installations fed from a private transformer, IS 732 Annex Y allows 6 % (lighting) and 8 % (other uses); from the public LV network, 3 % and 5 %.
* - V-11
  - Voltage at the load is from 90 % to 110 % of the nominal voltage
  - Warns when the voltage at the load is below or above the limits in `Project Settings` -> `Rules Check` (*Lowest voltage at loads*, *Highest voltage at loads*). This finds a wrong tap of the transformer or a low voltage of the grid, which the voltage drop does not show. In a time series the lowest and the highest hour count. In an unbalanced power flow the phases that the load uses count: phase to neutral, or phase to phase for a load between phases. The default of ±10 % is the range that IEC 60038 gives at the supply terminals. The supply rules of your country can be stricter, so check the limits.
```

### Rules for checking connectivity issues

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - V-04
  - Three phase load connected to three phase line
  - Checks whether three phase load elements are connected to three phase lines.
* - V-05
  - Phase of the load is set and is part of its circuit
  - Checks every single phase load, motor and generator, and three phase ones on a circuit with one or two phases. It fails when *Phase* is *As circuit* on a three phase circuit, when the load is on a phase that its circuit does not have, and when a load to neutral is on a circuit between two phases.
* - V-06
  - Phases of the device or line are part of the circuit above
  - Checks that a circuit only loses phases on its way to the loads: A-B may follow A-B-C, but B may not follow A.
* - V-07
  - Circuits connected together have the same phases
  - Checks that closed devices do not connect circuits with different phases, which would be a short circuit between the phases.
* - V-08
  - A single-phase cable or overhead line, or a device with one or two poles, needs its circuit phases set
  - Warns of a single phase cable, an overhead line (*Line (Custom Geometry)*) of the type *1 phase with neutral*, or an SP, SPN or DP device, on a circuit that has all three phases.
```

### Rules for generators

```{list-table}
:header-rows: 1
:widths: 10 30 60

* - ID
  - Rule
  - Description
* - V-09
  - Generator is not overloaded (S up to Sn, P up to Sn x PF)
  - Compares the load of each generator in service with its rated power `Sn`, and its active power with `Sn` x `PF`, also beside a grid. In a time series the hour with the largest load counts. Not checked in an unbalanced power flow.
* - V-10
  - Generator feeds both active and reactive power into the network
  - Warns when active power flows back into the generator, for example from solar inverters that give more than the load, and when it takes reactive power (leading power factor), for example from capacitors.
```
