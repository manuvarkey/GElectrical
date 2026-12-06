# Draft: pandapower issue (not yet posted)

Draft for the pandapower bug-report form (`01-bug-report.yml`),
<https://github.com/e2nIEE/pandapower/issues/new/choose>. Written 2026-12-06
for review; nothing has been posted. Related:
[calculations audit](2026-12-06-calculations-audit.md), ADR 0034.

---

**Title:** `runpp_3ph` silently ignores `consider_line_temperature`; via `user_pf_options` only R1/R2 are corrected, R0 is not

**Bug report checklist** (tick in the form): searched issues, read the
documentation, reproduced on the latest release (3.5.6), basic
troubleshooting.

## Issue Description and Traceback

There is no traceback; the results are silently wrong.

1. **The keyword is dropped.** `pp.runpp_3ph(net, consider_line_temperature=True)`
   is accepted through `**kwargs` but never passed to `_add_ppc_options`, so
   `net._options["consider_line_temperature"]` stays `False` and line
   resistance is not corrected for `net.line.temperature_degree_celsius`. No
   warning is raised. In 3.5.6 the `runpp_3ph` docstring lists the option
   ("Not tested with 3 Phase load flow"). On `develop` the docstring no longer
   mentions it, but the keyword is still swallowed silently.

2. **Through `user_pf_options` the correction is partial.** With
   `pp.set_user_pf_options(net, consider_line_temperature=True)` the option
   reaches `net._options`. `build_branch._calc_line_parameter` then corrects
   the positive- and negative-sequence R, but
   `pd2ppc_zero._add_line_sc_impedance_zero` applies a temperature correction
   only for `mode == "sc"` and `case == "min"`. In `pf_3ph` mode R0 stays at
   the 20 °C value, so the sequence networks are inconsistent (R1 at line
   temperature, R0 at 20 °C). This is the same on `develop`.

Related: #1196 listed `runpp_3ph` parameters that pf_3ph does not use, and
the maintainers' answer was that such parameters "should be deleted
completely from the function". The removal PR (#1417) was closed without
merging, and #1196 was closed in 2025. #3354 (docs) has since removed
`consider_line_temperature` from the docstring, but the function still
accepts it silently, and `user_pf_options` still enables it for half of the
model. #2327 (open) is a separate problem in the same correction factor:
`reference_temperature_degree_celsius` is ignored.

Context: we compute cable impedances from conductor data and need the
unbalanced power flow at operating temperature while the short-circuit
calculation uses 20 °C values (IEC 60909-0). For `runpp` the option works,
for `runpp_3ph` we currently have to scale R and R0 ourselves.

## Expected Behavior

Either

- `runpp_3ph` accepts `consider_line_temperature` (as `runpp` does) and
  applies `1 + alpha (T - 20)` to the line R of **all three** sequence
  networks (R1, R2 and R0), or
- if the option stays unsupported in `runpp_3ph` (as #1196 suggests),
  passing it (as a keyword or through `user_pf_options`) raises an error or
  at least a warning instead of being ignored or applied to only part of the
  model. Our preference is support, since temperature-corrected R matters
  as much for unbalanced LV feeders as for balanced ones.

## Reproducible Example

```python
import warnings
import pandapower as pp
from pandapower.pd2ppc import _pd2ppc
from pandapower.pd2ppc_zero import _pd2ppc_zero
from pandapower.pypower.idx_brch import BR_R


def make_net(temp):
    net = pp.create_empty_network()
    b1 = pp.create_bus(net, vn_kv=0.4)
    b2 = pp.create_bus(net, vn_kv=0.4)
    pp.create_ext_grid(net, b1, s_sc_max_mva=100, rx_max=0.1, x0x_max=1.0, r0x0_max=0.1)
    pp.create_line_from_parameters(net, b1, b2, length_km=0.2, r_ohm_per_km=0.2,
                                   x_ohm_per_km=0.08, c_nf_per_km=0, max_i_ka=0.3,
                                   r0_ohm_per_km=0.8, x0_ohm_per_km=0.32, c0_nf_per_km=0)
    net.line["temperature_degree_celsius"] = temp
    net.line["alpha"] = 0.004
    pp.create_asymmetric_load(net, b2, p_a_mw=0.03, p_b_mw=0.01, p_c_mw=0.01)
    return net


warnings.simplefilter("ignore")

# 1. Balanced power flow: the option works
for t in (20, 90):
    net = make_net(t)
    pp.create_load(net, 1, p_mw=0.05)
    net.asymmetric_load.in_service = False
    pp.runpp(net, consider_line_temperature=True)
    print(f"runpp      T={t:>2}  pl_mw={net.res_line.pl_mw.iat[0]:.6f}")

# 2. runpp_3ph: keyword accepted and silently ignored
for t in (20, 90):
    net = make_net(t)
    pp.runpp_3ph(net, consider_line_temperature=True)
    print(f"runpp_3ph  T={t:>2}  vm_a_pu={net.res_bus_3ph.vm_a_pu.iat[1]:.6f}"
          f"  option={net._options.get('consider_line_temperature')}")

# 3. runpp_3ph through user_pf_options: R1 corrected, R0 not
for t in (20, 90):
    net = make_net(t)
    pp.set_user_pf_options(net, consider_line_temperature=True)
    pp.runpp_3ph(net)
    _, ppc1 = _pd2ppc(net, 1)
    ppc0, _ = _pd2ppc_zero(net, 0)
    print(f"user_pf_options T={t:>2}  vm_a_pu={net.res_bus_3ph.vm_a_pu.iat[1]:.6f}"
          f"  R1_pu={ppc1['branch'][0, BR_R].real:.6f}"
          f"  R0_pu={ppc0['branch'][0, BR_R].real:.6f}")
```

Output with pandapower 3.5.6:

```
runpp      T=20  pl_mw=0.000641
runpp      T=90  pl_mw=0.000827
runpp_3ph  T=20  vm_a_pu=0.960625  option=False
runpp_3ph  T=90  vm_a_pu=0.960625  option=False
user_pf_options T=20  vm_a_pu=0.960625  R1_pu=0.750000  R0_pu=3.000000
user_pf_options T=90  vm_a_pu=0.955253  R1_pu=0.960000  R0_pu=3.000000
```

Case 2: identical results at 20 °C and 90 °C. Case 3: R1 is scaled by
1 + 0.004 × 70 = 1.28, R0 is not (expected 3.84 pu at 90 °C).

A possible fix: pass `consider_line_temperature=kwargs.get("consider_line_temperature", False)`
to `_add_ppc_options` in `runpp_3ph`, and in `_add_line_sc_impedance_zero`
apply `_end_temperature_correction_factor(net)` to R0 when
`mode != "sc"` and `net._options["consider_line_temperature"]` is set
(mirroring `build_branch._calc_line_parameter`).

## Installed Versions

- pandapower 3.5.6 (PyPI); the relevant code is unchanged on `develop`
  (checked 2026-12-06)
- Python 3.14.10, numpy 2.4.6, pandas 2.3.3, scipy 1.18.1
- Linux

## Label

`bug`, `powerflow`
