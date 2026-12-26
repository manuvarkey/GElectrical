#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#  
#  Copyright 2022 Manu Varkey <manuvarkey@gmail.com>
#  
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#  
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#  
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#  
#

from math import sin, cos, tan, atan, atan2, asin, log, sqrt, pi, inf
import warnings

import numpy as np
from numpy.linalg import norm, solve

# Matplotlib is imported in the plotting functions only, so the calculations
# can be used without it.

__all__ = ["Network",
           "resistance_plate", "resistance_pipe", "resistance_strip",
           "resistance_grid", "resistance_grid_schwarz",
           "resistance_grid_with_rods",
           "e_step_50", "e_touch_50", "e_step_70", "e_touch_70",
           "e_mesh_step", "e_mesh_step_grid",
           "e_touch_external", "e_touch_fence", "e_touch_fence_peripheral",
           "e_step_external", "surface_potential_hemisphere",
           "surface_potential_rod", "surface_potential_grid",
           "contour_distance", "touch_limit_ts4124", "step_limit_ts4124",
           "fault_current", "max_current_density", "current_ratio",
           "resistance_parallel", "rectangle", "points_in_polygon",
           "ElectrodesTouchError"]

# Limit visibility of modules to __all__
def __dir__():
    return __all__
    
# Global variables
def plot_cycler():
    from cycler import cycler
    return (cycler(color=list('grcy')))
eplot_linewidth = 3

## Resistance functions
    
def resistance_plate(rho, A, h, method='IEEE142'):
    """ Resistance of a buried horizontal plate

        rho: resistivity (ohm-m)
        A: plate area, one face (m^2); a square plate is treated as a
           round plate of equal area, radius a = sqrt(A/pi)
        h: burial depth (m)
        method: 'IEEE142' - Dwight, IEEE Std 142-2007 Table 4-5, buried
                            horizontal round plate at depth s/2 (default):
                            rho/(8a) + rho/(4 pi s)(1 - 7a^2/(12 s^2)
                            + 33 a^4/(40 s^4)), s = 2h. Series form; use
                            for h greater than about a/2.
                'S34'     - ENA EREC S34 Formula R2:
                            rho/(8a)(1 + a/(2.5 h + a))
    """
    a = sqrt(A/pi)
    if method == 'IEEE142':
        s = 2*h
        return rho/(8*a) + rho/(4*pi*s)*(1 - 7*a**2/(12*s**2)
                                         + 33*a**4/(40*s**4))
    elif method == 'S34':
        return rho/(8*a)*(1 + a/(2.5*h + a))
    raise ValueError("method must be 'IEEE142' or 'S34'")

def resistance_pipe(rho, L, d):
    """ As per IEEE 80
    
        rho: resistivity (ohm-m)
        L: length of pipe (m)
        d: dia of pipe (m)
    """
    return rho/(2*pi*L)*(log(8*L/d) - 1)

def resistance_strip(rho, L, w, t, method='IEEE142', thickness=0.0):
    """ Resistance of a straight horizontal strip or round conductor

        rho: resistivity (ohm-m)
        L: length of strip (m)
        w: depth of burial (m)
        t: width of strip, or 2 x diameter for a round conductor (m)
        method: formula to use
            'IEEE142' - Dwight, IEEE Std 142-2007 Table 4-5, buried
                        horizontal strip of width t and given thickness
                        (thickness < t/8), at depth w (default). For a
                        round conductor, t = 2 x diameter gives a thin
                        strip of the same equivalent radius (within about
                        1 % of the Table 4-5 buried wire formula).
            'S34'     - ENA EREC S34 Formula R7 (from BS EN 50522; same as
                        IS 3043:2018 clause 14.2.3):
                        rho/(2 pi L) ln(2 L/d), d = t/2 (half-width of tape
                        or diameter of round conductor). Ignores w; valid
                        for burial depth 0.5-0.6 m and L <= 60 sqrt(rho).
        thickness: strip thickness (m), used by 'IEEE142' only
    """
    if method == 'S34':
        return rho/(2*pi*L)*log(2*L/(t/2))
    elif method == 'IEEE142':
        Lh = L/2  # Table 4-5 uses length 2L
        a, b, s = t, thickness, 2*w
        return rho/(4*pi*Lh)*(log(4*Lh/a) + (a**2 - pi*a*b)/(2*(a + b)**2)
                              + log(4*Lh/s) - 1 + s/(2*Lh)
                              - s**2/(16*Lh**2) + s**4/(512*Lh**4))
    raise ValueError("method must be 'IEEE142' or 'S34'")
        
def resistance_grid(rho, A, L, h=0.5):
    """ Return grid resistance as per IEEE 80
    
        rho: resistivity (ohm-m)
        A: area occupied by the ground grid (m^2)
        L: total buried length of conductors (m)
        h: depth of grid (m)
    """
    return rho*(1/L + 1/sqrt(20*A)*(1 + 1/(1+h*sqrt(20/A))))

# Factor k against total number of rods, digitised from ENA EREC S34
# Figure B.1 (chart range 0-72 rods)
_S34_FIG_B1_K = np.array([[0, 0], [4, 2.6], [8, 4.3], [12, 5.3], [16, 6],
                          [20, 6.5], [24, 6.8], [40, 8], [64, 9], [72, 9.2]])

def _pchip(x, xp, yp):
    """ Monotone piecewise cubic Hermite interpolation (Fritsch-Carlson)
        of scalar x on the points (xp, yp). Does not overshoot the data.
    """
    xp = np.asarray(xp, dtype=float)
    yp = np.asarray(yp, dtype=float)
    h = np.diff(xp)
    delta = np.diff(yp) / h
    # Derivatives at the data points
    m = np.zeros_like(yp)
    for i in range(1, len(xp) - 1):
        if delta[i-1] * delta[i] > 0:
            w1 = 2*h[i] + h[i-1]
            w2 = h[i] + 2*h[i-1]
            m[i] = (w1 + w2) / (w1/delta[i-1] + w2/delta[i])
    for i, j, k in ((0, 0, 1), (-1, -1, -2)):  # one-sided end derivatives
        hj, hk = h[j], h[k]
        d = ((2*hj + hk)*delta[j] - hj*delta[k]) / (hj + hk)
        if np.sign(d) != np.sign(delta[j]):
            d = 0.0
        elif np.sign(delta[j]) != np.sign(delta[k]) and abs(d) > abs(3*delta[j]):
            d = 3*delta[j]
        m[i] = d
    i = min(max(np.searchsorted(xp, x) - 1, 0), len(xp) - 2)
    t = (x - xp[i]) / h[i]
    return ((2*t**3 - 3*t**2 + 1)*yp[i] + (t**3 - 2*t**2 + t)*h[i]*m[i]
            + (-2*t**3 + 3*t**2)*yp[i+1] + (t**3 - t**2)*h[i]*m[i+1])

def _schwarz_k(h, A, ratio):
    """ Coefficients k1, k2 of Schwarz's formula, IEEE 80 Figure 25.

        Linear equations of curves A (h = 0), B (h = sqrt(A)/10) and
        C (h = sqrt(A)/6), interpolated linearly in h and held at curve C
        for deeper grids. ratio = length-to-width ratio of the grid.
    """
    ratio = max(ratio, 1/ratio)
    ka = (-0.04*ratio + 1.41, 0.15*ratio + 5.50)
    kb = (-0.05*ratio + 1.20, 0.10*ratio + 4.68)
    kc = (-0.05*ratio + 1.13, -0.05*ratio + 4.40)  # k2 as printed
    hb, hc = sqrt(A)/10, sqrt(A)/6
    if h <= hb:
        f, k0, k1 = h/hb, ka, kb
    elif h <= hc:
        f, k0, k1 = (h - hb)/(hc - hb), kb, kc
    else:
        return kc
    return tuple(x0 + (x1 - x0)*f for x0, x1 in zip(k0, k1))

def resistance_grid_schwarz(rho, A, Lc, h, d, Lr=0, nR=0, d_r=None,
                            ratio=1.0, k1=None, k2=None):
    """ Grid resistance, with or without rods, by Schwarz's equations,
        IEEE 80 Eqs. (53)-(56)

        rho: resistivity (ohm-m)
        A: area covered by the grid (m^2)
        Lc: total length of grid conductors (m)
        h: grid depth (m); h = 0 for conductors on the surface
        d: grid conductor diameter (m)
        Lr: length of each rod (m)
        nR: number of rods in area A
        d_r: rod diameter (m), required when nR > 0
        ratio: length-to-width ratio of the grid, for k1 and k2
        k1, k2: override the coefficients read from IEEE 80 Figure 25
    """
    if k1 is None or k2 is None:
        k1_fig, k2_fig = _schwarz_k(h, A, ratio)
        k1 = k1_fig if k1 is None else k1
        k2 = k2_fig if k2 is None else k2
    a = d/2
    a_ = sqrt(a*2*h) if h > 0 else a
    R1 = rho/(pi*Lc)*(log(2*Lc/a_) + k1*Lc/sqrt(A) - k2)  # Eq. (54)
    if not nR:
        return R1
    if d_r is None:
        raise ValueError('d_r (rod diameter) is required when nR > 0')
    b = d_r/2
    R2 = rho/(2*pi*nR*Lr)*(log(4*Lr/b) - 1
                          + 2*k1*Lr/sqrt(A)*(sqrt(nR) - 1)**2)  # Eq. (55)
    Rm = rho/(pi*Lc)*(log(2*Lc/Lr) + k1*Lc/sqrt(A) - k2 + 1)  # Eq. (56)
    return (R1*R2 - Rm**2)/(R1 + R2 - 2*Rm)  # Eq. (53)

def resistance_grid_with_rods(rho, A, L_E, L_R, N, S, d, w, b=None,
                              method='IEEE80', h=0.5, ratio=1.0):
    """ Return grid resistance with earth rods as per ENA EREC S34

        rho: resistivity (ohm-m)
        A: area occupied by the ground grid (m^2)
        L_E: length of horizontal electrode (m)
        L_R: length of vertical rod electrode (m)
        N: total number of rods
        S: seperation between rods (m)
        d: diameter of rod electrode (m)
        w: width of tape (m); used as b = w/pi when b is not given
        b: equivalent diameter of the grid conductor (m) in R12. Overrides w.
           S34 Appendix A and the worked examples (6.1.1, 6.5.1) use the
           conductor diameter (b = d for a round conductor; for a tape,
           b = perimeter/pi as in Formula P1). Appendix B.1.7 prints
           b = w/pi, which is the default.

        method: 'IEEE80' - Schwarz's equations, IEEE 80 Eqs. (53)-(56),
                           via resistance_grid_schwarz (default). Uses b as
                           the grid conductor diameter, h and ratio; S is
                           not used.
                'S34'    - ENA EREC S34 Formulae R4-R6 (below)
        h: grid depth (m), 'IEEE80' only
        ratio: grid length-to-width ratio, 'IEEE80' only

        Factor k is interpolated from ENA EREC S34 Figure B.1, which covers
        0-72 rods; for N > 72, k is held at the chart end value (9.2).
    """
    if b is None:
        b = w/pi
    if method == 'IEEE80':
        return resistance_grid_schwarz(rho, A, L_E, h, b, L_R, N, d, ratio)
    elif method != 'S34':
        raise ValueError("method must be 'IEEE80' or 'S34'")
    N_max = _S34_FIG_B1_K[-1, 0]
    if N > N_max:
        warnings.warn('N = {} is beyond ENA EREC S34 Figure B.1 (0-{:g} rods);'
                      ' factor k held at {:g}'.format(N, N_max,
                                                     _S34_FIG_B1_K[-1, 1]))
    k = _pchip(min(N, N_max), _S34_FIG_B1_K[:,0], _S34_FIG_B1_K[:,1])

    r = sqrt(A/pi)
    R1 = rho/(4*r) + rho/L_E
    
    R_R = rho/(2*pi*L_R)*(log(8*L_R/d)-1)
    alpha = rho/(2*pi*R_R*S)
    R2 = R_R*(1+k*alpha)/N
    
    R12 = R1 - rho/(pi*L_E)*(log(L_R/b)-1)
    
    R_E = (R1*R2 - R12**2)/(R1 + R2 - 2*R12)
    return R_E

## Touch & step potential fucntions

def _c_s(rho, rho_s, h_s):
    """ Surface layer derating factor, IEEE 80 Eq. (27) """
    return 1 - 0.09*(1-rho/rho_s)/(2*h_s+0.09)

def e_step_50(rho, rho_s, h_s, t_s):
    """ Tolerable step voltage, 50 kg body, as per IEEE 80 Eq. (29)

        rho: resistivity (ohm-m)
        rho_s: resistivity of surface layer (ohm-m)
        h_s = thickness of surface layer (m)
        t_s = shock duration (s)
    """
    return (1000 + 6*_c_s(rho, rho_s, h_s)*rho_s)*0.116/sqrt(t_s)

def e_touch_50(rho, rho_s, h_s, t_s):
    """ Tolerable touch voltage, 50 kg body, as per IEEE 80 Eq. (32)

        rho: resistivity (ohm-m)
        rho_s: resistivity of surface layer (ohm-m)
        h_s = thickness of surface layer (m)
        t_s = shock duration (s)
    """
    return (1000 + 1.5*_c_s(rho, rho_s, h_s)*rho_s)*0.116/sqrt(t_s)

def e_step_70(rho, rho_s, h_s, t_s):
    """ Step potential calculation as per IEEE 80
    
        rho: resistivity (ohm-m)
        rho_s: resistivity of surface layer (ohm-m)
        h_s = thickness of surface layer (m)
        t_s = shock duratioin (s)
    """
    E_step_70 = (1000 + 6*_c_s(rho, rho_s, h_s)*rho_s)*0.157/sqrt(t_s)
    return E_step_70
    
def e_touch_70(rho, rho_s, h_s, t_s):
    """ Touch potential calculation as per IEEE 80
    
        rho: resistivity (ohm-m)
        rho_s: resistivity of surface layer (ohm-m)
        h_s = thickness of surface layer (m)
        t_s = shock duratioin (s)
    """
    E_touch_70 = (1000 + 1.5*_c_s(rho, rho_s, h_s)*rho_s)*0.157/sqrt(t_s)
    return E_touch_70
    
def e_mesh_step(rho, Lc, Lp, A, Lx, Ly, D, Lr, Nr, d, h, Ig, Dm=None,
                rods_on_perimeter=True):
    """ Mesh and step voltage as per IEEE 80 Eqs. (80)-(94), for square,
        rectangular, L-shaped and other irregular grids

        Parameters:
            rho: resistivity (ohm-m)
            Lc: total length of horizontal grid conductor (m)
            Lp: peripheral length of the grid (m)
            A: area of the grid (m^2)
            Lx: maximum length of the grid in the x direction (m)
            Ly: maximum length of the grid in the y direction (m)
            D: spacing between parallel conductors (m)
            Lr: length of each earth rod (m)
            Nr: number of earth rods
            d: diameter of the grid conductors (m)
            h: grid burial depth (m)
            Ig: maximum grid current (A)
            Dm: maximum distance between any two points on the grid (m);
                defaults to sqrt(Lx^2 + Ly^2), i.e. n_d = 1 (square,
                rectangular and L-shaped grids)
            rods_on_perimeter: True for rods in the corners and along the
                perimeter (K_ii = 1, L_M from Eq. (91)); False for no rods
                or a few rods inside the grid only (K_ii from Eq. (82),
                L_M from Eq. (90))
        Return:
            Em: mesh voltage (V)
            Es: step voltage (V)
    """
    L_R = Lr*Nr  # Total length of all earth rods (m)
    h0 = 1  # Grid reference depth (m)
    if Dm is None:
        Dm = sqrt(Lx**2 + Ly**2)

    # Grid shape components, Eqs. (84)-(88). Each reduces to 1 for the
    # shapes where IEEE 80 sets it to 1.
    n_a = 2*Lc/Lp
    n_b = sqrt(Lp/(4*sqrt(A)))
    n_c = (Lx*Ly/A)**(0.7*A/(Lx*Ly))
    n_d = Dm/sqrt(Lx**2 + Ly**2)
    n = n_a*n_b*n_c*n_d

    Kh = sqrt(1+h/h0)
    perimeter_rods = Nr and rods_on_perimeter
    if perimeter_rods:
        Kii = 1
    else:
        Kii = 1/(2*n)**(2/n)

    Ki = 0.644 + 0.148*n
    Km = 1/(2*pi)*( log(D**2/(16*h*d) + (D+2*h)**2/(8*D*d) - h/(4*d))  \
                    + Kii/Kh*log(8/(pi*(2*n-1))) )
    Ks = 1/(pi)*( 1/(2*h) + 1/(D+h) + 1/D*(1-0.5**(n-2)) )

    if perimeter_rods:
        L_M = Lc + (1.55 + 1.22*(Lr/sqrt(Lx**2+Ly**2)))*L_R  # Eq. (91)
    else:
        L_M = Lc + L_R  # Eq. (90)
    Em = rho*Km*Ki*Ig/L_M
    Es = rho*Ks*Ki*Ig/(0.75*Lc + 0.85*L_R)

    return Em, Es

def e_mesh_step_grid(rho, Lx, Ly, Lr, Nx, Ny, Nr, d, h, Ig,
                     rods_on_perimeter=True):
    """ Mesh and step voltage of a rectangular grid as per IEEE 80

        Parameters:
            rho: resistivity (ohm-m)
            Lx: maximum length of the grid in the x direction (m)
            Ly: maximum length of the grid in the y direction (m)
            Lr: average earth rod length (m)
            Nx: number of grid conductors in x direction
            Ny: number of grid conductors in y direction
            Nr: number of earth rods
            d: diameter of the earth conductors (m)
            h: grid burial depth (m)
            Ig: maximum grid current (A)
            rods_on_perimeter: see e_mesh_step
        Return:
            Em: mesh voltage (V)
            Es: step voltage (V)
    """

    # Calculate geometric parameters
    A = Lx*Ly  # Area of grid
    Lc = Lx*Nx + Ly*Ny  # Total length of horizontal conductor in the grid (m)
    Lp = (Lx + Ly)*2  # Length of perimeter conductor (m)
    D = ( (Lx/(Ny-1)) + (Ly/(Nx-1)) )/2  # Spacing between parallel conductors
                                         # in the mesh (m)
    return e_mesh_step(rho, Lc, Lp, A, Lx, Ly, D, Lr, Nr, d, h, Ig,
                       rods_on_perimeter=rods_on_perimeter)

## Surface potential functions (ENA EREC S34 Appendix B.3)

def _s34_ke(h, d, D, n_A, n_B):
    """ Factor k_e of ENA EREC S34 Formula P1 """
    n = sqrt(n_A*n_B)
    return 1/pi*(0.5*log(h/d) + 1/(2*h) + 1/(0.5 + D) + 1/D*(1 - 0.5**(n-2)))

def _s34_kd(L_T, L_p):
    """ Factor k_d of ENA EREC S34 Formula P1 """
    return 0.7 + 0.3*L_T/L_p

def e_touch_external(rho, I_E, L_T, L_p, h, d, D, n_A, n_B):
    """ External touch potential 1 m beyond the edge of the grid electrode,
        ENA EREC S34 Formula P1

        rho: resistivity (ohm-m)
        I_E: current passing to ground through the electrode (A)
        L_T: total buried conductor length including connected rods (m)
        L_p: perimeter conductor length including connected rods (m)
        h: grid depth (m)
        d: equivalent conductor diameter = perimeter of conductor/pi (m)
        D: average spacing between parallel grid conductors (m)
        n_A, n_B: number of parallel grid conductors in each direction
    """
    return _s34_ke(h, d, D, n_A, n_B)*_s34_kd(L_T, L_p)*rho*I_E/L_T

def e_touch_fence(rho, I_E, L_T, L_p, h, d, D, n_A, n_B):
    """ External touch potential at a separately earthed fence 2 m from the
        grid electrode, ENA EREC S34 Formula P2 (k_f = 0.26 k_e)

        Parameters as e_touch_external. The divisor is L_T, as in worked
        example 6.1.5 (169 V) and as implied by "k_f is applied in place of
        k_e"; Formula P2 as printed divides by L_p.
    """
    return 0.26*e_touch_external(rho, I_E, L_T, L_p, h, d, D, n_A, n_B)

def e_touch_fence_peripheral(rho, I_E, L_T, L_p, h, d, S):
    """ External touch potential at a fence with a buried peripheral
        conductor 1 m outside it, ENA EREC S34 Formula P3, as printed:
        k_fe = 1/2 ln(h/d) - 1/4 ln((S^2 + 0.5^2)^2) + 1/4 ln(S^4 + S^2)

        rho, I_E, L_T, L_p, h, d: as e_touch_external
        S: distance between the outermost grid conductor and the next
           nearest parallel conductor (m)

        S34 has no worked example for P3, so it is not checked against a
        published value. The divisor is L_T, as for e_touch_fence.
    """
    k_fe = 0.5*log(h/d) - 0.25*log((S**2 + 0.5**2)**2) + 0.25*log(S**4 + S**2)
    return k_fe*_s34_kd(L_T, L_p)*rho*I_E/L_T

def e_step_external(rho, I_E, R_E, x):
    """ Step potential (1 m step) on the outside edge of a grid,
        ENA EREC S34 Formula P5

        rho: resistivity (ohm-m)
        I_E: electrode current (A)
        R_E: electrode resistance (ohm)
        x: distance from the centre of the grid (m), x > r = rho/(4 R_E)
    """
    r = rho/(4*R_E)
    return rho*I_E/(2*pi*r)*(asin(r/x) - asin(r/(x + 1)))

def surface_potential_hemisphere(rho, I, x):
    """ Surface potential at distance x (m) from a hemisphere electrode,
        ENA EREC S34 Formula P6.1
    """
    return rho*I/(2*pi*x)

def surface_potential_rod(rho, I, L_R, x):
    """ Surface potential at distance x (m) from a vertical rod of length
        L_R (m), ENA EREC S34 Formula P6.2
    """
    return rho*I/(2*pi*L_R)*log(L_R/x + sqrt(1 + L_R**2/x**2))

def surface_potential_grid(rho, I, R_E, x):
    """ Surface potential at distance x (m) from the centre of a buried grid
        of resistance R_E (ohm), ENA EREC S34 Formula P6.3; x > rho/(4 R_E)
    """
    r = rho/(4*R_E)
    return rho*I/(2*pi*r)*asin(r/x)

def contour_distance(A, V_x, U_E):
    """ Distance (m) from the edge of a grid to the surface potential contour
        V_x (V), ENA EREC S34 Formula P7

        A: grid area (m^2)
        V_x: contour potential (V), V_x < U_E
        U_E: earth potential rise (V)
    """
    if V_x >= U_E:
        raise ValueError('V_x must be lower than U_E')
    return sqrt(A/pi)*(1/sin(V_x*pi/(2*U_E)) - 1)

## Permissible touch and step potentials (ENA TS 41-24 Tables 1 and 2)

_TS4124_TIMES = (0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0,
                 1.1, 1.2, 1.3, 1.4, 1.5, 2.0, 3.0, 5.0, 10.0)
_TS4124_TOUCH = {
    'bare_feet': (521, 462, 407, 313, 231, 166, 128, 106, 92, 84, 80, 76, 73,
                  71, 69, 67, 63, 60, 58, 57),
    'shoes_soil': (2070, 1808, 1570, 1179, 837, 578, 420, 332, 281, 250, 233,
                   219, 209, 200, 193, 188, 173, 162, 156, 153),
    'shoes_chippings_75': (2341, 2043, 1773, 1331, 944, 650, 471, 371, 314,
                           279, 259, 244, 232, 223, 215, 209, 192, 180, 173,
                           170),
    'shoes_chippings_150': (2728, 2379, 2064, 1548, 1095, 753, 544, 428, 361,
                            321, 298, 280, 266, 255, 246, 239, 220, 205, 198,
                            194),
    'hand_to_hand': (1114, 968, 836, 639, 484, 368, 276, 221, 191, 172, 161,
                     152, 146, 141, 137, 134, 125, 119, 115, 114),
}
_TS4124_STEP = {
    'bare_feet': (22753, 19763, 17077, 12715, 8905, 6044, 4290, 3320, 2770,
                  2434, 2249, 2098, 1992, 1897, 1823, 1771, 1616, 1503, 1442,
                  1412),
    'shoes_soil': (inf,)*8 + (21608, 19067, 17571, 16460, 15575, 14839,
                              14267, 13826, 12629, 11727, 11250, 11012),
    'shoes_chippings_75': (inf,)*8 + (24906, 21976, 20253, 18971, 17951,
                                      17103, 16445, 15936, 14557, 13517,
                                      12967, 12692),
    'shoes_chippings_150': (inf,)*10 + (24083, 22559, 21347, 20338, 19555,
                                        18951, 17311, 16074, 15420, 15092),
}

def _ts4124_lookup(table, t, surface, interpolate):
    if surface not in table:
        raise ValueError('surface must be one of ' + ', '.join(table))
    values = table[surface]
    times = _TS4124_TIMES
    if t <= 0:
        raise ValueError('t must be positive')
    if t < times[0]:
        warnings.warn('t = {} s is below the shortest tabulated time ({} s);'
                      ' the {} s value is returned'.format(t, times[0],
                                                           times[0]))
        return float(values[0])
    if t >= times[-1]:
        return float(values[-1])
    i = int(np.searchsorted(times, t, side='right'))  # times[i-1] <= t < times[i]
    if t == times[i-1]:
        return float(values[i-1])
    if interpolate == 'conservative':
        return float(values[i])  # next longer time, lower limit
    elif interpolate == 'linear':
        v0, v1 = values[i-1], values[i]
        if v0 == inf:
            return inf
        return float(v0 + (v1 - v0)*(t - times[i-1])/(times[i] - times[i-1]))
    raise ValueError("interpolate must be 'conservative' or 'linear'")

def touch_limit_ts4124(t, surface='shoes_chippings_75',
                       interpolate='conservative'):
    """ Permissible touch potential (V), ENA TS 41-24 Table 1

        t: fault clearance time (s)
        surface: 'bare_feet', 'shoes_soil' (shoes on soil or outdoor
            concrete), 'shoes_chippings_75', 'shoes_chippings_150' (or dry
            concrete), 'hand_to_hand'
        interpolate: between tabulated times, 'conservative' returns the
            value at the next longer tabulated time; 'linear' interpolates
            linearly. Times of 10 s or more return the >= 10 s value.
    """
    return _ts4124_lookup(_TS4124_TOUCH, t, surface, interpolate)

def step_limit_ts4124(t, surface='shoes_chippings_75',
                      interpolate='conservative'):
    """ Permissible step potential (V), ENA TS 41-24 Table 2

        t, interpolate: as touch_limit_ts4124
        surface: 'bare_feet', 'shoes_soil', 'shoes_chippings_75',
            'shoes_chippings_150'

        Returns math.inf where the table states the limit cannot
        foreseeably be exceeded (25 kV or greater).
    """
    return _ts4124_lookup(_TS4124_STEP, t, surface, interpolate)

## Fault current functions

def fault_current(Un, c, Z):
    """ Fault current calculation as per IEC-60909
    
        Un: Nominal line-line voltage (V)
        c: Voltage factor
        Z: Complex impedence
    """
    return c*Un/(sqrt(3)*abs(Z))

def max_current_density(rho, t, method='S34'):
    """ Electrode maximum current density

        rho: resistivity (ohm-m)
        t: Loading time (s)
        method: 'S34'     - ENA EREC S34 Formula C2, 1e3 sqrt(57.7/(rho t)),
                            as used for ENA TS 41-24 Table 8 (default)
                'IEEE142' - IEEE Std 142-2007 Eq. (4.2), I = 1140 d/sqrt(rho t)
                            A per metre of rod (d in mm, rho in ohm-cm),
                            divided by the rod surface area per metre
                            (pi d/1000 m^2): 1.14e5/pi / sqrt(rho t)
                            = 3.63e4/sqrt(rho t), rho in ohm-m.
                            Eq. (4.2) is stated for rods, to prevent
                            smoking electrodes; it is about 4.8 times the
                            'S34' and 'IS3043' limits.
                'IS3043'  - IS 3043:2018 clause 15.3 b),
                            7.57e3/sqrt(rho t) (0.34 % below 'S34')
        return (A/m2)
    """
    if method == 'IEEE142':
        return 1.14e5/pi/sqrt(rho*t)
    elif method == 'IS3043':
        return 7.57e3/sqrt(rho*t)
    elif method == 'S34':
        return 1e3*sqrt(57.7/(rho*t))
    raise ValueError("method must be 'IEEE142', 'S34' or 'IS3043'")

def current_ratio(rho, R, C, Un, A, L):
    """ Current ratio by C factor method as per ENA EREC S34
    
        rho: resistivity (ohm-m)
        R: combined sorce and destination resistance
        C: C factor
        Un: System voltage (kV)
        A: Cross sectional area (mm2)
        L: Cable length (km)
    """
    return C/(A+9*Un) / sqrt((C/(A+9*Un) + R/L)**2 + 0.6*(rho/(A*Un))**0.1)

# Convinience functions

def resistance_parallel(*res):
    """ Return effective of parallel resistances """
    R = 0
    for r in res:
        R += r**-1
    return R**-1
    
def rectangle(loc, x_l, y_l):
    """ Return a rectangular polygon
        loc: (x,y) coordinates of start location
        x_l: length of rectangle along x
        y_l: width of rectangle along y
    """
    
    x,y = loc
    return ((x,y), (x+x_l, y), (x+x_l, y+y_l), (x, y+y_l), (x,y))

def points_in_polygon(points, polygon, tol=1e-9):
    """ Find which points are inside a polygon or on its edge

        points: array (m, 2) of points
        polygon: corner points of the polygon, closed or not
        Returns: boolean array (m)
    """
    points = np.asarray(points, dtype=float)[:, :2]
    corners = np.asarray(polygon, dtype=float)[:, :2]
    if np.allclose(corners[0], corners[-1]):
        corners = corners[:-1]
    x, y = points[:, 0], points[:, 1]
    inside = np.zeros(len(points), dtype=bool)
    edge = np.zeros(len(points), dtype=bool)
    for (x0, y0), (x1, y1) in zip(corners, np.roll(corners, -1, axis=0)):
        # Points on the edge: no distance to the line, between its ends
        dx, dy = x1 - x0, y1 - y0
        length = np.hypot(dx, dy)
        if length <= tol:
            continue
        along = ((x - x0)*dx + (y - y0)*dy)/length
        across = ((x - x0)*dy - (y - y0)*dx)/length
        edge |= (np.abs(across) <= tol) & (along >= -tol) & (along <= length + tol)
        # Ray to the right: each crossing changes inside and outside
        if y0 != y1:
            crosses = (y0 > y) != (y1 > y)
            inside ^= crosses & (x < x0 + (y - y0)*dx/dy)
    return inside | edge


## CALCULATION ELEMENT CLASSES


def _pot_coefficients(points, loc, normal, radius, rho):
    """ Potential at each point for 1 A from each disc element, with the
        image of the element above the ground surface

        points: (m, 3); loc, normal: (n, 3); radius: (n)
        Returns: array (m, n)
    """
    result = 0
    for sign in (1, -1):  # the element and its image
        flip = np.array([1, 1, sign])
        d = points[:, None, :] - (loc*flip)[None, :, :]
        z2 = np.einsum('mnk,nk->mn', d, normal*flip)**2  # along the normal
        r2 = np.maximum(np.einsum('mnk,mnk->mn', d, d) - z2, 0)  # in the plane
        a2 = radius**2
        A = r2 + z2 - a2
        alpha = np.sqrt(np.maximum((A + np.sqrt(A**2 + 4*a2*z2))/2, 0))
        result = result + rho/(4*pi*radius)*np.arctan2(radius, alpha)
    return result


def _line_coefficients(points, loc, span, line_radius, rho):
    """ Potential at each point for 1 A from each element taken as a straight
        line that gives off its current evenly along its length, with its
        image. A point on the conductor is taken at its surface.

        points: (m, 3); loc: centres (n, 3); span: vectors from end to end
        (n, 3); line_radius: radius of the conductor (n)
        Returns: array (m, n)
    """
    result = 0
    length = norm(span, axis=1)
    unit = span/length[:, None]
    for sign in (1, -1):  # the element and its image
        flip = np.array([1, 1, sign])
        d = points[:, None, :] - (loc*flip)[None, :, :]
        along = np.einsum('mnk,nk->mn', d, unit*flip)
        across2 = np.maximum(np.einsum('mnk,mnk->mn', d, d) - along**2, line_radius**2)
        u, v = along + length/2, along - length/2
        # ln((u + |u|')/(v + |v|')) as two terms that keep their precision
        root = np.sqrt(across2)
        result = result + rho/(4*pi*length)*(np.arcsinh(u/root) - np.arcsinh(v/root))
    return result


def _count(length, size):
    """ Number of elements of an electrode dimension: at least one """
    return max(1, int(length/size + 1e-9))


class DiscreteElement:
    """Base class for all unit elements"""
    
    def __init__(self, loc, rho):
        self.loc = np.array(loc)
        self.rho = rho
        
    def pot_coeff_self(self, loc):
        """ Function to compute self potencial coefficient"""
        pass
    
    def pot_coeff(self, loc, mirror=False):
        """ Function to compute mutual potencial coefficient"""
        pass

    
class DiscreteElementCylindrical(DiscreteElement):
    """ 1D approximation for cylindrical elememt
        Uses radial current distribution upto critical distance and 
        spherical distribution beyond critical distance
    """
    
    def __init__(self, loc, rho, radius, length):
        DiscreteElement.__init__(self, loc, rho)
        self.radius = radius
        self.length = length
        self.crit_d = self.length  # Distance upto which radial current 
                                   # distribution holds

    def pot_coeff_self(self):
        coeff = self.rho/(4*pi)*(1/self.crit_d \
                                 + 2*log(self.crit_d/self.radius)/self.length)
        return coeff
        
    def pot_coeff(self, loc, mirror=False):
        crit_d = 2*self.length  # Distance upto which radial current 
                                # distribution holds
        if mirror == False:
            dist = norm(loc - self.loc)
        else:
            mirror_loc = np.copy(self.loc)
            mirror_loc[2] = -mirror_loc[2]
            dist = norm(loc - mirror_loc)
        
        if dist <= self.radius:
            raise ValueError('Coordinates within element boundary')
        elif dist < self.crit_d:  # assume radial current distribution
            coeff = self.rho/(4*pi)*(1/self.crit_d \
                                     + 2*log(self.crit_d/dist)/self.length)
        else:  # assume spherical current distribution
            coeff = self.rho/(4*pi*dist)
        return coeff


class DiscreteElementPlate(DiscreteElement):
    """ Circular plate elememt
        Uses equations from the paper:
        Ground impedance of cylindrical metal plate buried in homogeneous earth
        - Slavko Vujević, Zdenko Balaž and Dino Lovrić
    """
    
    def __init__(self, loc, rho, area, normal):
        DiscreteElement.__init__(self, loc, rho)
        self.area = area
        self.normal = np.array(normal)
        self.span = None  # piece of a strip or rod: vector from end to end
        self.line_radius = None  # and radius of the round conductor
        # The piece of the electrode that the element stands for: the vectors
        # along its two sides; the second is None for a round rod
        self.sides = None
        self.radius = sqrt(area/pi)
        
    def pot_coeff_self(self):
        a = self.radius
        coeff = self.rho/(8*a)
        return coeff
        
    def pot_coeff(self, loc, mirror=False):
        a = self.radius
        normal = self.normal
        if mirror == False:
            d = loc - self.loc
        else:
            mirror_loc = np.copy(self.loc)
            mirror_loc[2] = -mirror_loc[2]
            normal = normal * np.array([1, 1, -1])
            d = loc - mirror_loc
        z = abs(np.dot(normal, d))
        r = norm(d - normal * np.dot(normal, d))
        A = r**2 + z**2 - a**2
        alpha = sqrt(max((A + sqrt(A**2 + 4 * a**2 * z**2))/2, 0))
        coeff = self.rho/(4*pi*a)*atan2(a, alpha)
        return coeff


# Deprecated misspelled class names, kept for backward compatibility
DescreteElement = DiscreteElement
DescreteElementCylindrical = DiscreteElementCylindrical
DescreteElementPlate = DiscreteElementPlate


## NETWORK ELEMENT CLASSES


class NetworkElement:
    """Base class for all earth electrod primitives"""
    
    def __init__(self, loc, rho):
        self.loc = np.array(loc)
        self.rho = rho
        self.elements = []
        self.id = None  # name given by the user, for results by electrode
        self.size = None  # element size of this electrode, None: of the model
        
    def discretise(self):
        self.elements = []
        
    def get_discrete_elements(self):
        return self.elements

    # Deprecated misspelled names, kept for backward compatibility
    def descretise(self, *args, **kwargs):
        warnings.warn('descretise() is deprecated; use discretise()',
                      DeprecationWarning, stacklevel=2)
        return self.discretise(*args, **kwargs)

    def get_descrete_elements(self):
        warnings.warn('get_descrete_elements() is deprecated; use '
                      'get_discrete_elements()', DeprecationWarning,
                      stacklevel=2)
        return self.get_discrete_elements()
        
        
class NetworkElementPlate(NetworkElement):
    
    def __init__(self, loc, rho, w, h, n_cap=[1,0,0], h_cap=[0,0,1]):
        NetworkElement.__init__(self, loc, rho)
        self.w = w
        self.h = h
        self.n_cap = np.array(n_cap) / norm(n_cap)
        self.h_cap = np.array(h_cap) / norm(h_cap)
        self.w_cap = np.cross(self.h_cap, self.n_cap)
        
    def discretise(self, size):
        NetworkElement.discretise(self)
        nw = _count(self.w/2, size)
        nh = _count(self.h/2, size)
        delta_w = self.w/(2*nw) * self.w_cap
        delta_h = self.h/(2*nh) * self.h_cap
        area = self.w/nw * self.h/nh / 4
        for i in range(-nw, nw):
            for j in range(-nh, nh):
                loc = (self.loc + delta_w/2 + delta_h/2) + delta_w*i + delta_h*j
                element = DiscreteElementPlate(loc, self.rho, area, self.n_cap)
                element.sides = (delta_h, delta_w)
                self.elements.append(element)


class NetworkElementStrip(NetworkElement):
    
    def __init__(self, loc, rho, w, loc_end):
        NetworkElement.__init__(self, loc, rho)
        self.w = w
        self.loc_end = np.array(loc_end)
        
    def discretise(self, size):
        NetworkElement.discretise(self)
        length = norm(self.loc - self.loc_end)
        n = _count(length, size)
        delta = length/n
        delta_vec = (self.loc_end - self.loc)/length*delta
        n_cap = [0,0,1]
        area = self.w * norm(delta_vec)
        for i in range(0, n):
            loc = (self.loc + delta_vec/2) + delta_vec * i
            element = DiscreteElementPlate(loc, self.rho, area, n_cap)
            # A thin strip acts as a round conductor of a quarter of its width
            element.span, element.line_radius = delta_vec, self.w/4
            element.sides = (delta_vec, self.w*np.cross(n_cap, delta_vec)/delta)
            self.elements.append(element)
            
    
class NetworkElementPipe(NetworkElement):
    
    def __init__(self, loc, rho, radius, loc_end):
        NetworkElement.__init__(self, loc, rho)
        self.radius = radius
        self.loc_end = np.array(loc_end)
        
    def discretise(self, size):
        NetworkElement.discretise(self)
        
        def perp_vec(vec): 
            a,b,c = vec
            if a != 0 or b != 0:
                v1 = np.array((b,-a,0))
            else:
                v1 = np.array((0,-c,b))
            return v1 / norm(v1)
            
        length = norm(self.loc - self.loc_end)
        n = _count(length, size)
        delta = length/n
        delta_vec = (self.loc_end - self.loc)/length*delta
        h_cap = delta_vec / norm(delta_vec)
        n_cap = perp_vec(h_cap)
        area = 2*pi*self.radius*delta/2  # Plate has two sides so eq area halfed
        for i in range(0, n):
            loc = (self.loc + delta_vec/2) + delta_vec * i
            element = DiscreteElementPlate(loc, self.rho, area, n_cap)
            element.span, element.line_radius = delta_vec, self.radius
            element.sides = (delta_vec, None)
            self.elements.append(element)
            
            
def _segment_distance(p0, p1, q0, q1):
    """ Smallest distance between two line segments and the place on the
        first one """
    p0, p1, q0, q1 = (np.asarray(v, dtype=float) for v in (p0, p1, q0, q1))
    u, v, w = p1 - p0, q1 - q0, p0 - q0
    a, b, c, d, e_ = u @ u, u @ v, v @ v, u @ w, v @ w
    det = a*c - b*b
    pairs = []
    if det > 1e-12*a*c:  # not parallel: closest points of the two lines
        s, t = (b*e_ - c*d)/det, (a*e_ - b*d)/det
        if 0 <= s <= 1 and 0 <= t <= 1:
            pairs.append((p0 + s*u, q0 + t*v))
    # Otherwise the closest place is at an end of one of them
    for end in (q0, q1):
        pairs.append((p0 + min(1, max(0, (end - p0) @ u/a))*u, end))
    for end in (p0, p1):
        pairs.append((end, q0 + min(1, max(0, (end - q0) @ v/c))*v))
    return min(((float(norm(x - y)), x) for x, y in pairs), key=lambda item: item[0])


class ElectrodesTouchError(ValueError):
    """ Electrodes of two subnets touch, so they are one electrode """

    def __init__(self, id_a, id_b, loc):
        ValueError.__init__(self, 'Electrodes of two subnets touch at '
                            '(%.2f, %.2f, %.2f)' % tuple(loc))
        self.ids = (id_a, id_b)
        self.loc = tuple(float(v) for v in loc)


## NETWORK CLASS
        
    
class Network:
    """Class for network definition and solving"""
    
    def __init__(self, rho, Ig):
        """ rho: resistivity
            Ig: array of grid current injection 
        """
        self.rho = rho
        self.Ig = [Ig]
        
        self.elements = [[]]
        self.clear_model()
        
    @property
    def descrete_elements(self):
        """ Deprecated alias of discrete_elements """
        warnings.warn('descrete_elements is deprecated; use discrete_elements',
                      DeprecationWarning, stacklevel=2)
        return self.discrete_elements

    def clear_model(self):
        """ Clear calculation variables """
        self.discrete_elements = []
        self.subnet_sizes = []
        self.A = None
        self.B = None
        self.X = None
        self.lines = False  # strips and rods as line sources
        self.owners = []  # (subnet, electrode) of each discrete element
        self.R = None  # resistance matrix of the subnets
        self.I_unit = None  # element currents for 1 A into each subnet
        self.I = None
        self.V = None
        self.XX = None
        self.YY = None
        self.Vg = None
        
    # Model formulation functions
        
    def __add__(self, obj):
        retobj = Network(self.rho, 0)
        retobj.Ig = self.Ig + obj.Ig
        retobj.elements = self.elements + obj.elements
        return retobj
    
    def add_subnet(self, Ig):
        self.Ig.append(Ig)
        self.elements.append([])
        self.clear_model()

    def _add_element(self, element, size, id):
        element.size = size
        element.id = id
        self.elements[-1].append(element)

    def add_strip(self, loc_start, loc_end, w, size=None, id=None):
        """ Add strip element
        
            loc_start: Start coordinates of strip
            loc_end: End coordinates of strip
            w: Strip width
            size: Element size of this strip (default: of the model)
            id: Name for results by electrode, see get_mesh()
        """
        element = NetworkElementStrip(np.array(loc_start), 
                                      self.rho, w, np.array(loc_end))
        self._add_element(element, size, id)
        
    def add_rod(self, loc, radius, length, size=None, id=None):
        """ Add a vertical rod/ pipe element
        
            loc: Coordinates of pipe (z coordinate defines the rod top)
            radius: Rod radius
            length: Rod length
            size, id: see add_strip()
        """
        loc_start = np.array(loc)
        loc_end = np.array(loc) + np.array([0,0,-length])
        element = NetworkElementPipe(loc_start, self.rho, radius, loc_end)
        self._add_element(element, size, id)
    
    def add_mesh(self, loc, Lx, Ly, Nx, Ny, w, size=None, id=None):
        """ Add a uniform mesh earthing grid
        
            loc: Start coordinates of grid
            Lx: maximum length of the grid in the x direction (m)
            Ly: maximum length of the grid in the y direction (m)
            Nx: number of grid conductors in x direction
            Ny: number of grid conductors in y direction
            w: Strip width
            size, id: see add_strip()
        """
        if Nx < 2 or Ny < 2:
            raise ValueError('A mesh needs at least 2 conductors in each direction')
        
        for i in range(Nx):
            loc_start = np.array(loc) + np.array([0, i*Ly/(Nx-1), 0])
            loc_end = loc_start + np.array([Lx, 0, 0])
            self.add_strip(loc_start, loc_end, w, size, id)
        for i in range(Ny):
            loc_start = np.array(loc) + np.array([i*Lx/(Ny-1), 0, 0])
            loc_end = loc_start + np.array([0, Ly, 0])
            self.add_strip(loc_start, loc_end, w, size, id)
            
    def add_plate(self, loc, w, h, n_cap=[1,0,0], h_cap=[0,0,1], size=None,
                  id=None):
        """ Add plate element
        
            loc: Coordinates of pipe (z coordinate defines the rod top)
            w: Width of plate
            h: Height of plate
            n_cap: Normal vector perpendicular to plate
            h_cap: Vector in the direction of plate height
            size, id: see add_strip()
        """
        element = NetworkElementPlate(loc, self.rho, w, h, n_cap, h_cap)
        self._add_element(element, size, id)
        
    # Solution functions
    
    def mesh_geometry(self, desc_size=0.2):
        """Descretise geometry"""
        
        if not self.elements[-1]:
            raise Exception('No problem geometry found')
            
        # Results of an earlier geometry no longer apply
        self.clear_model()
        
        self._check_subnets_apart()
        # Step 1: discretise each electrode
        elements, owners = [], []
        for k, subnet in enumerate(self.elements):
            for i, element in enumerate(subnet):
                element.discretise(element.size or desc_size)
                for discrete_element in element.get_discrete_elements():
                    elements.append(discrete_element)
                    owners.append((k, i))
        # Step 2: leave out elements that lie on another one
        kept = self._separate_elements(elements, owners)
        self.discrete_elements = [elements[i] for i in kept]
        self.owners = [owners[i] for i in kept]
        subnets = [owner[0] for owner in self.owners]
        self.subnet_sizes = [subnets.count(k) for k in range(len(self.elements))]
        return len(self.discrete_elements)

    def _check_subnets_apart(self):
        """ Raise ElectrodesTouchError if a strip or rod of one subnet
            touches a strip or rod of another one """
        lines = [(k, element.id, element.loc, element.loc_end,
                  element.w/2 if isinstance(element, NetworkElementStrip) else element.radius)
                 for k, subnet in enumerate(self.elements) for element in subnet
                 if isinstance(element, (NetworkElementStrip, NetworkElementPipe))]
        for i, (k, id_a, p0, p1, width_a) in enumerate(lines):
            for j, id_b, q0, q1, width_b in lines[i + 1:]:
                if j == k:
                    continue
                gap = width_a + width_b
                # Quick test: the boxes around the two lines are apart
                if (np.any(np.minimum(p0, p1) - gap > np.maximum(q0, q1))
                        or np.any(np.minimum(q0, q1) - gap > np.maximum(p0, p1))):
                    continue
                distance, loc = _segment_distance(p0, p1, q0, q1)
                if distance < gap:
                    raise ElectrodesTouchError(id_a, id_b, loc)

    def _separate_elements(self, elements, owners):
        """ Indices of the elements to calculate with.

            Where electrodes cross, two elements can lie on each other: the
            centre of each is on the disc of the other. Both then have the
            same potential for any current, so the current cannot be divided
            between them and the equations have no single solution. In one
            subnet the second element adds nothing and is left out. In two
            subnets the electrodes touch, which is an error of the model.
        """
        if not elements:
            return []
        LOC = np.array([element.loc for element in elements], dtype=float)
        radius = np.array([element.radius for element in elements])
        # Boxes of the largest radius: only elements in neighbouring boxes
        # can lie on each other
        boxes = np.floor(LOC/radius.max()).astype(int)
        neighbours = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1)
                      for k in (-1, 0, 1)]
        filled = {}
        kept = []
        # Larger elements first, so a small one is the one left out
        for i in sorted(range(len(elements)), key=lambda i: (-radius[i], i)):
            x, y, z = (int(v) for v in boxes[i])
            near = [j for dx, dy, dz in neighbours
                    for j in filled.get((x + dx, y + dy, z + dz), ())
                    if norm(LOC[i] - LOC[j]) < min(radius[i], radius[j])]
            for j in near:
                if owners[i][0] != owners[j][0]:
                    raise ElectrodesTouchError(
                        self._electrode(owners[j]).id, self._electrode(owners[i]).id, LOC[i])
            if not near:
                kept.append(i)
                filled.setdefault((x, y, z), []).append(i)
        return sorted(kept)

    def _electrode(self, owner):
        return self.elements[owner[0]][owner[1]]
            
    def generate_model(self, desc_size=0.25):
        """Formulate system of equations"""
        
        if not self.elements[-1]:
            raise Exception('No problem geometry found')
        
        self.mesh_geometry(desc_size)
        
        n = len(self.discrete_elements)
        k = len(self.elements)
        
        #
        # Total k subnets
        #
        # AX = B ; the system of equation to be solved (n1+n2+...+nk + k) x (n1+n2+...+nk + k)
        #
        # sum{(Pij+Pij')*Ii} - V1 = 0  -- n1 equations
        # sum{(Pij+Pij')*Ii} - V2 = 0  -- n2 equations
        # ...
        # sum{(Pij+Pij')*Ii} - Vk = 0  -- nk equations
        # 
        # I11 + I12 + ... + I1n1 + 0*V1 + 0*V2 ... + 0*Vk = Ig1
        # I21 + I22 + ... + I2n2 + 0*V1 + 0*V2 ... + 0*Vk = Ig2
        # ...
        # Ik1 + Ik2 + ...  + Iknk + 0*V1 + 0*V2 ... + 0*Vk = Igk
        #
        # X = [I11 I12 ... Iij ... In V1 V2 ... Vk]
        #
        # A is of form
        # | nxn | nxk |        | A1 | A2 |
        # | kxn | kxk |        | A3 | 0 |
        #
        # B is of form
        # | nx1 |              | 0  |
        # | kx1 |              | Ig |
        #
        
        # B matrix
        self.B = np.zeros((n+k, 1))
        self.B[n:(n+k), 0] = self.Ig
        
        # A matrix
        self.A = np.zeros((n+k, n+k))
        
        # A1 - P(n x n)
        for i, element_cur in enumerate(self.discrete_elements):
            for j, element_rem in enumerate(self.discrete_elements):
                if i == j:  # set diag terms
                    self.A[i,i] = element_cur.pot_coeff_self() \
                                  + element_cur.pot_coeff(element_cur.loc, 
                                                           mirror=True)
                else:  # set off diag terms
                    # Potential at element i for the current of element j
                    self.A[i,j] = element_rem.pot_coeff(element_cur.loc) \
                                  + element_rem.pot_coeff(element_cur.loc, 
                                                          mirror=True)
        
        # A2 - V(n x k)
        A2 = np.zeros((n, k))
        cum_index = 0
        for slno, n_subnet in enumerate(self.subnet_sizes):
            A2[cum_index:(cum_index+n_subnet), slno] = -1
            cum_index += n_subnet
        self.A[0:n, n:(n+k)] = A2
        
        # A3 - 1(k x n)
        A3 = -A2.T
        self.A[n:(n+k), 0:n] = A3
        
    def generate_model_fast(self, desc_size=0.25, progress=None, lines=False):
        """ Formulate system of equations
            Assume circular plate discretisation for fast calculation 

            progress: function called with the part done (0 to 1). An
                      exception raised in it stops the calculation.
            lines: Take the pieces of strips and rods as line sources instead
                   of discs. The result then settles as the elements get
                   smaller. With discs it is best for rod elements about as
                   long as the circumference of the rod, and gets worse again
                   for shorter ones.
        """
        
        if not self.elements[-1]:
            raise Exception('No problem geometry found')
        
        self.mesh_geometry(desc_size)
        
        n = len(self.discrete_elements)
        k = len(self.elements)
        
        #
        # Total k subnets
        #
        # AX = B ; the system of equation to be solved (n1+n2+...+nk + k) x (n1+n2+...+nk + k)
        #
        # sum{(Pij+Pij')*Ii} - V1 = 0  -- n1 equations
        # sum{(Pij+Pij')*Ii} - V2 = 0  -- n2 equations
        # ...
        # sum{(Pij+Pij')*Ii} - Vk = 0  -- nk equations
        # 
        # I11 + I12 + ... + I1n1 + 0*V1 + 0*V2 ... + 0*Vk = Ig1
        # I21 + I22 + ... + I2n2 + 0*V1 + 0*V2 ... + 0*Vk = Ig2
        # ...
        # Ik1 + Ik2 + ...  + Iknk + 0*V1 + 0*V2 ... + 0*Vk = Igk
        #
        # X = [I11 I12 ... Iij ... In V1 V2 ... Vk]
        #
        # A is of form
        # | nxn | nxk |        | A1 | A2 |
        # | kxn | kxk |        | A3 | 0 |
        #
        # B is of form
        # | nx1 |              | 0  |
        # | kx1 |              | Ig |
        #
        
        # B matrix
        self.B = np.zeros((n+k, 1))
        self.B[n:(n+k), 0] = self.Ig
        
        # A matrix
        self.A = np.zeros((n+k, n+k))
        
        # A1 - P(n x n)
        
        LOC, normal, radius = self._element_arrays()
        self.lines = lines
        is_line = np.array([lines and element.span is not None
                            for element in self.discrete_elements])
        if is_line.any():
            line_elements = [element for element, line in zip(self.discrete_elements, is_line) if line]
            span = np.array([element.span for element in line_elements], dtype=float)
            line_radius = np.array([element.line_radius for element in line_elements])
        block = max(1, 2000000//n)  # rows at a time, to limit the memory
        for start in range(0, n, block):
            stop = min(start + block, n)
            # Potential at each element of the block for the current of
            # every element
            if not is_line.all():
                self.A[start:stop, np.flatnonzero(~is_line)] = _pot_coefficients(
                    LOC[start:stop], LOC[~is_line], normal[~is_line], radius[~is_line], self.rho)
            if is_line.any():
                self.A[start:stop, np.flatnonzero(is_line)] = _line_coefficients(
                    LOC[start:stop], LOC[is_line], span, line_radius, self.rho)
            if progress is not None:
                progress(stop/n)
        
        # A2 - V(n x k)
        A2 = np.zeros((n, k))
        cum_index = 0
        for slno, n_subnet in enumerate(self.subnet_sizes):
            A2[cum_index:(cum_index+n_subnet), slno] = -1
            cum_index += n_subnet
        self.A[0:n, n:(n+k)] = A2
        
        # A3 - 1(k x n)
        A3 = -A2.T
        self.A[n:(n+k), 0:n] = A3
        
    def solve_model(self):
        """Solve system of equations"""
        
        if not self.discrete_elements:
            raise Exception('No model generated')
        
        k = len(self.elements)
        
        n = len(self.discrete_elements)
        # Solve for 1 A into each subnet at once; any other currents are a
        # weighted sum of these solutions
        unit = np.zeros((n+k, k))
        unit[n:, :] = np.eye(k)
        try:
            X = solve(self.A, unit)
        except np.linalg.LinAlgError:
            raise ValueError('The equations have no single solution; check '
                             'for electrodes on top of each other') from None
        R = X[n:, :]
        # The resistance matrix of real electrodes is symmetric and positive.
        # Anything else is a numerical failure, never a result.
        if (not np.all(np.isfinite(X)) or np.any(np.diag(R) <= 0)
                or np.any(np.abs(R - R.T) > 0.05*np.sqrt(np.outer(np.diag(R), np.diag(R))))):
            raise ValueError('The solution is not physical; change the element '
                             'size or check for electrodes on top of each other')
        self.I_unit = X[:n, :]
        self.R = (R + R.T)/2
        self.set_currents(self.Ig)

    def set_currents(self, Ig):
        """ Set the current into each subnet of a solved model. The geometry
            is not solved again.

            Ig: one current for each subnet, A. Complex values (phasors) are
                allowed; potentials are then complex too.
        """
        if self.I_unit is None:
            raise Exception('Model not solved')
        Ig = np.asarray(Ig)
        if Ig.shape != (len(self.elements),):
            raise ValueError('One current for each subnet is needed')
        self.Ig = list(Ig)
        self.I = self.I_unit @ Ig
        self.V = self.R @ Ig
        self.X = np.concatenate((self.I, self.V))[:, None]
        self.XX = self.YY = self.Vg = None

    def resistance_matrix(self):
        """ Resistances of the subnets, ohm (not rounded)

            R[k, k]: resistance of subnet k to remote earth, with the others
                     in place but without a net current
            R[k, j]: transfer resistance: voltage of subnet k for 1 A into
                     subnet j
        """
        if self.R is None:
            raise Exception('Model not solved')
        return self.R.copy()

    def get_mesh(self):
        """ The discretised geometry as arrays with one row for each element:
            loc, normal, area, radius, subnet, electrode (index in the
            subnet), id (of the electrode), current (None if not solved),
            sides (of the piece of the electrode: two vectors, the second
            None for a round rod) and line_radius (radius of a strip or rod
            as a round conductor, None for a plate)
        """
        if not self.discrete_elements:
            raise Exception('No model generated')
        loc, normal, radius = self._element_arrays()
        return {'loc': loc, 'normal': normal, 'radius': radius,
                'sides': [element.sides for element in self.discrete_elements],
                'line_radius': [element.line_radius for element in self.discrete_elements],
                'area': pi*radius**2,
                'subnet': np.array([owner[0] for owner in self.owners]),
                'electrode': np.array([owner[1] for owner in self.owners]),
                'id': [self._electrode(owner).id for owner in self.owners],
                'current': None if self.I is None else np.array(self.I)}

    def _element_arrays(self):
        return (np.array([element.loc for element in self.discrete_elements], dtype=float),
                np.array([element.normal for element in self.discrete_elements], dtype=float),
                np.array([element.radius for element in self.discrete_elements]))
    
    def get_resistance(self):
        """Get overall resistance of grid"""
        
        if self.X is None:
            raise Exception('Model not solved')
        
        res = self.V / self.Ig
        return np.round(res, 3)
    
    def gpr(self):
        """ Calculate ground potential rise of grid
        """
        
        if self.V is None:
            raise Exception('Model not solved')
            
        return np.round(self.V, 3)
    
    def get_point_potential(self, loc):
        """ Get potential at a fixed location
        
            loc: Location for calculation
        """
        if self.X is None:
            raise Exception('Model not solved')
            
        v = 0
        for slno, element in enumerate(self.discrete_elements):
            coeff = element.pot_coeff(loc) + element.pot_coeff(loc, mirror=True)
            v += coeff * self.I[slno]
        return v
    
    def solve_surface_potential(self, grid=(20,20), 
                                xlim=(-20, 20), ylim=(-20, 20)):
        """ Solve for surface potentials on a uniform grid
        
            grid: (nx, ny) -> number of calculation points along x & y 
            xlim: x limits for calculation
            ylim: y limits for calculation
        """
        
        if self.X is None:
            raise Exception('Model not solved')
            
        X, Y = np.meshgrid(np.linspace(*xlim, grid[0]), 
                           np.linspace(*ylim, grid[1]))
        V = X*0.0
        for i, (XX, YY) in enumerate(zip(X, Y)):
            for j, (x, y) in enumerate(zip(XX, YY)):
                loc = np.array([x,y,0])
                V[i, j] = self.get_point_potential(loc)
        self.XX = X
        self.YY = Y
        self.Vg = V
        
    def solve_surface_potential_fast(self, grid=(20,20), 
                                     xlim=(-20, 20), ylim=(-20, 20), 
                                     save_results=True):
        """ Solve for surface potentials on a uniform grid
            Assumes sperical potential distribution of elements for fast 
            calculation 

            grid: (nx, ny) -> number of calculation points along x & y 
            xlim: x limits for calculation
            ylim: y limits for calculation
            save_results: True: Save results
                          False: Return voltage array on instead of saving the 
                                 results for external analysis
        """
        
        # Form calculation mesh
        XX, YY = np.meshgrid(np.linspace(*xlim, grid[0]), 
                             np.linspace(*ylim, grid[1]))
        VV = self.surface_potential_map(np.linspace(*xlim, grid[0]),
                                        np.linspace(*ylim, grid[1]))
        
        if save_results:
            self.XX = XX
            self.YY = YY
            self.Vg = VV
        else:
            return VV
        
    def surface_potential_map(self, x, y, progress=None):
        """ Potential of the ground surface on a grid of points, V

            Each element is a point source, as in
            solve_surface_potential_fast(). In a model of line sources
            (generate_model_fast(lines=True)) the elements that are longer
            than they are deep are lines, as points would be too uneven.

            x, y: coordinates of the columns and rows of the grid
            progress: see generate_model_fast()
            Returns: array (len(y), len(x))
        """
        XX, YY = np.meshgrid(x, y)
        return self.surface_potential_points(XX.ravel(), YY.ravel(), progress).reshape(XX.shape)

    def surface_potential_points(self, px, py, progress=None):
        """ Potential of the ground surface at single points, V, as
            surface_potential_map() but at any points

            px, py: arrays of the x and y coordinates of the points
            progress: see generate_model_fast()
            Returns: array of the shape of px
        """
        if self.X is None:
            raise Exception('Model not solved')
        px, py = np.asarray(px, dtype=float), np.asarray(py, dtype=float)
        shape = px.shape
        px, py = px.ravel(), py.ravel()
        LOC, _normal, _radius = self._element_arrays()
        # Elements to take as lines
        length = np.array([0.0 if element.span is None else norm(element.span)
                           for element in self.discrete_elements])
        near = self.lines & (length > np.abs(LOC[:, 2]))
        LOC, I = LOC[~near], self.I[~near]
        if near.any():
            line_elements = [element for element, line in zip(self.discrete_elements, near) if line]
            line_loc = np.array([element.loc for element in line_elements], dtype=float)
            span = np.array([element.span for element in line_elements], dtype=float)
            line_radius = np.array([element.line_radius for element in line_elements])
        V = np.zeros(px.shape, dtype=np.result_type(self.I, float))
        block = max(1, 4000000//len(self.I))  # points at a time
        for start in range(0, len(px), block):
            part = slice(start, start + block)
            d = np.sqrt((px[part, None] - LOC[None, :, 0])**2
                        + (py[part, None] - LOC[None, :, 1])**2 + LOC[None, :, 2]**2)
            # Symmetry allows doubling of voltage on account of mirror geometry
            V[part] = (self.rho/(2*pi)/d) @ I
            if near.any():
                points = np.stack((px[part], py[part], np.zeros(px[part].shape)), axis=1)
                V[part] += _line_coefficients(points, line_loc, span, line_radius, self.rho) @ self.I[near]
            if progress is not None:
                progress(min(1.0, (start + block)/len(px)))
        return V.reshape(shape)

    def touch_voltage_map(self, x, y, subnet=0, potential=None):
        """ Voltage between metal connected to a subnet and the ground
            surface, V. It is a touch voltage only at points from which such
            metal can be reached.

            x, y: see surface_potential_map()
            potential: result of surface_potential_map(x, y), if known
        """
        if potential is None:
            potential = self.surface_potential_map(x, y)
        return np.abs(self.V[subnet] - potential)

    def step_voltage_map(self, x, y, step_size=1.0, progress=None):
        """ Largest voltage between each point and the points one step away in
            16 directions, V

            x, y: see surface_potential_map(); the points must be evenly
                  spaced, the same in x and y, and at most half a step apart
        """
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        spacing = x[1] - x[0]
        steps = np.concatenate((np.diff(x), np.diff(y)))
        if np.any(np.abs(steps - spacing) > 1e-6*spacing):
            raise ValueError('The points must be evenly spaced')
        if spacing > step_size/2*(1 + 1e-9):
            raise ValueError('The points must be at most half a step apart')
        # Calculate a margin of one step around the points
        n = int(np.ceil(step_size/spacing - 1e-9))
        margin = spacing*np.arange(1, n + 1)
        xm = np.concatenate((x[0] - margin[::-1], x, x[-1] + margin))
        ym = np.concatenate((y[0] - margin[::-1], y, y[-1] + margin))
        V = self.surface_potential_map(xm, ym, progress)
        return self._step_voltages(V, 1/spacing, step_size)[n:-n, n:-n]

    @staticmethod
    def _step_voltages(V, mesh_no, step_size):
        """ Largest voltage to a point one step away, for potentials V on a
            grid with mesh_no points per metre. Values within one step of the
            edge of the grid are not valid.
        """
        directions = np.array([(1,0) , (0,1),
                               (0.707,0.707), (-0.707, 0.707),
                               (0.5, 0.866), (-0.5, 0.866),
                               (0.866, 0.5), (-0.866, 0.5)])
        step_array = np.round(directions * mesh_no * step_size)
        V_step = np.zeros(V.shape)
        for x_shift, y_shift in step_array.astype('i'):
            # V is indexed [y, x]
            V0 = np.roll(V, (-y_shift, -x_shift), axis=(0, 1))
            V1 = np.roll(V, (y_shift, x_shift), axis=(0, 1))
            # Rounding the shift to whole samples changes the step length
            # slightly; scale the difference back to step_size.
            scale = step_size*mesh_no/np.hypot(x_shift, y_shift)
            V_step = np.maximum(V_step, scale*np.maximum(np.absolute(V0-V),
                                                         np.absolute(V1-V)))
        return V_step

    def mesh_voltage(self, polygon_points, mesh_no=10, 
                     plot=False, plot_type='fill', levels=10, grid_spacing=1,
                     subnet=0):
        """ Find mesh voltage in the passed polygon
        
            Parameters:
                polygon: Corner points of polygon (m)
                mesh_no: Number of points per m for calculation
                plot: Plot mesh voltages
                plot_type: May take values 'contour', 'fill', 'values'
                levels: Number of levels for contour/ fill plot
                grid_spacing: Spacing of plot grid
            Returns:
                (location of max mesh voltage, maximum mesh voltage)
        """
        polygon_array = np.array(polygon_points)
        
        # Find limits of polygon and find voltages at corresponding mesh
        x0 = np.min(polygon_array[:,0])
        x1 = np.max(polygon_array[:,0])
        y0 = np.min(polygon_array[:,1]) + 1/mesh_no  # Hack to cutoff transition 
                                                     # from 0 to first point
        y1 = np.max(polygon_array[:,1])
        xlim = (x0,x1)
        ylim = (y0,y1)
        x_samples = int((x1-x0)*mesh_no) + 1
        y_samples = int((y1-y0)*mesh_no) + 1
        grid = (x_samples, y_samples)
        V = self.solve_surface_potential_fast(grid, xlim, ylim, 
                                              save_results=False)
        
        # Prepare mask with polygon
        xx, yy = np.meshgrid(np.linspace(x0, x1, x_samples),
                             np.linspace(y0, y1, y_samples))
        index_array = np.hstack((xx.flatten()[:,np.newaxis], 
                                 yy.flatten()[:,np.newaxis]))
        flags = points_in_polygon(index_array, polygon_array).reshape((grid[1], grid[0]))
             
        # Find mesh voltage from masked voltage
        V_masked = (self.gpr()[subnet] - V) * flags  #TODO
        v_max = np.max(V_masked)
        index_max = np.where(V_masked == v_max)
        loc_max = (xx[index_max][0], yy[index_max][0])
        
        # Plot if called for
        if plot:
            self.plot_surface_potential(xlim, ylim, plot_type=plot_type, 
                                        plot_data=(xx, yy, V_masked), 
                                        title='Mesh voltage profile',
                                        levels=levels, 
                                        grid_spacing=grid_spacing)
                                    
        return np.round(loc_max, 3), np.round(v_max, 3)
        
    def step_voltage(self, polygon_points, mesh_no=14, step_size=1, 
                     plot=False, plot_type='fill', levels=10, grid_spacing=1):
        """ Find step voltage in the passed polygon
            Function shifts voltage mesh grids in 8 directions for evaluation
            of step voltage at various points
            
            Parameters:
                polygon: Corner points of polygon (m)
                mesh_no: Number of points per m for calculation
                step_size: Step size for step voltage calculation (m)
                plot: Plot mesh voltages
                plot_type: May take values 'contour', 'fill', 'values'
                levels: Number of levels for contour/ fill plot
                grid_spacing: Spacing of plot grid
            Returns:
                (location of max step voltage, maximum step voltage)
        """
        polygon_array = np.array(polygon_points)
        offset = step_size  # Offset for computation 
        
        # Find limits of polygon and find voltages at corresponding mesh
        # Sample spacing is exactly 1/mesh_no and the grid starts one step
        # outside the polygon, so polygon corners lie on grid points and a
        # shift of mesh_no*step_size samples is one step long.
        x0 = np.min(polygon_array[:,0]) - offset
        y0 = np.min(polygon_array[:,1]) - offset
        x_samples = int(np.ceil(round((np.max(polygon_array[:,0]) + offset
                                       - x0)*mesh_no, 9))) + 1
        y_samples = int(np.ceil(round((np.max(polygon_array[:,1]) + offset
                                       - y0)*mesh_no, 9))) + 1
        x1 = x0 + (x_samples - 1)/mesh_no
        y1 = y0 + (y_samples - 1)/mesh_no
        xlim = (x0, x1)
        ylim = (y0, y1)
        grid = (x_samples, y_samples)
        V = self.solve_surface_potential_fast(grid, xlim, ylim, 
                                              save_results=False)
        
        # Prepare mask with polygon
        xx, yy = np.meshgrid(np.linspace(x0, x1, x_samples),
                             np.linspace(y0, y1, y_samples))
        index_array = np.hstack((xx.flatten()[:,np.newaxis], 
                                 yy.flatten()[:,np.newaxis]))
        flags = points_in_polygon(index_array, polygon_array).reshape((grid[1], grid[0]))
        
        # Compute step voltage array in various directions
        V_step = self._step_voltages(V, mesh_no, step_size)
        
        # Mask required values
        V_masked = V_step * flags
        v_max = np.max(V_masked)
        index_max = np.where(V_masked == v_max)
        loc_max = (xx[index_max][0], yy[index_max][0])
        
        # Plot if called for
        if plot:
            self.plot_surface_potential(xlim, ylim, plot_type=plot_type, 
                                        plot_data=(xx, yy, V_masked), 
                                        title='Step voltage profile',
                                        levels=levels, 
                                        grid_spacing=grid_spacing)
        return np.round(loc_max, 3), np.round(v_max, 3)
        
    def plot_surface_potential(self, xlim=(-20, 20), ylim=(-20, 20), 
                               plot_type='fill', levels=10, grid_spacing=1, 
                               plot_data=None, 
                               title='Surface potential distribution'):
        """ Plot surface potential evaluated using solve_surface_potential(...) 
            or solve_surface_potential_fast(...)
        
            xlim: x limits for plot
            ylim: y limits for plot            
            plot_type: May take values 'contour', 'fill', 'values'
            levels: Number of levels for contour/ fill plot
            grid_spacing: Spacing of plot grid
            plot_data: (xx, yy, v) -> use custom plot data
            title: Display title
        """
        
        if plot_data is None:
            if self.Vg is None:
                raise Exception('Surface potential not solved')
            XX = self.XX
            YY = self.YY
            V = self.Vg
        else:
            XX, YY, V = plot_data
            
        import matplotlib.pyplot as plt
        ax = plt.figure().add_subplot()
        
        # Plot surface potential
        if plot_type == 'fill':
            contour_plot = ax.contourf(XX, YY, V, levels, cmap="plasma")
            cbar = plt.colorbar(contour_plot)
            # cbar.set_label('Volts', loc='bottom')
        elif plot_type == 'values':
            ax.scatter(XX, YY, color='blue', marker='.')  # plot points
            for i in range(XX.shape[0]):
                for j in range(XX.shape[1]):
                    value = round(V[i,j])
                    ax.annotate(str(value),xy=(XX[i,j], YY[i,j]))
        elif plot_type == 'contour':
            contour_plot = ax.contour(XX, YY, V, levels, cmap="plasma")
            ax.clabel(contour_plot, inline=True)

        
        # Plot problem geometry as lines
        styler = plot_cycler()
        for subnet, style in zip(self.elements, styler):
            for element in subnet:
                if isinstance(element, NetworkElementStrip) \
                   or isinstance(element, NetworkElementPipe):
                    start = element.loc
                    end = element.loc_end
                    X = [start[0], end[0]]
                    Y = [start[1], end[1]]
                    ax.plot(X, Y, **style, linewidth=eplot_linewidth)  # plot line
                if isinstance(element, NetworkElementPlate):
                    c1 = element.loc - element.w_cap*element.w/2 \
                         - element.h_cap*element.h/2
                    c2 = c1 + element.w_cap * element.w
                    c3 = c2 + element.h_cap * element.h
                    c4 = c3 - element.w_cap * element.w
                    X = [c1[0], c2[0], c3[0], c4[0], c1[0]]
                    Y = [c1[1], c2[1], c3[1], c4[1], c1[1]]
                    ax.plot(X, Y, **style, linewidth=eplot_linewidth)  # plot line
        
        ax.set_xticks(np.arange(*xlim, grid_spacing))
        ax.set_yticks(np.arange(*ylim, grid_spacing))
        ax.grid()
        ax.set(xlim=xlim, ylim=ylim, xlabel='X', ylabel='Y')
        plt.title(title)
        plt.show()
    
    def plot_geometry_3d(self, xlim=(-20, 20), ylim=(-20, 20), zlim=(-5, 5), 
                         ground=True, ground_pot=False, 
                         current_distribution=False, 
                         normal=False, normal_scale=0.5, 
                         title='Problem geometry'):
        """ Display problem geometry and solutions in 3D
           
            xlim: x limits for plot
            ylim: y limits for plot   
            zlim: z limits for plot
            ground: Display ground
            ground_pot: Plot surface potential
            current_distribution: Plot current distribution
            normal: Show discrete element normal vectors
            normal_scale: Discrete element normal vector scale
            title: Display title
        """
        
        if ((ground_pot is True) or (current_distribution is True) \
           or (normal is True)) and self.X is None:
            raise Exception('Model not solved')
            
        import matplotlib.pyplot as plt
        ax = plt.figure().add_subplot(projection='3d')
        
        if ground:
            # Plot XY plane
            X, Y = np.meshgrid(np.linspace(*xlim), np.linspace(*ylim))
            Z = X*0
            ax.plot_surface(X, Y, Z, alpha=0.1, color='blue')
        
        if ground_pot:
            # Plot surface voltage contour
            contour_plot = ax.contourf(self.XX, self.YY, self.Vg, zdir='z', 
                                       offset=0, cmap="plasma", alpha=0.7)
            cbar = plt.colorbar(contour_plot, pad=0.1)
            # cbar.set_label('Volts', loc='bottom')
            
        # Plot direction vectors for discrete elements
        if normal:
            X = []
            Y = []
            Z = []
            U = []
            V = []
            W = []    
            for desc_element in self.discrete_elements:
                if isinstance(desc_element, DiscreteElementPlate):
                    x, y, z = desc_element.loc
                    u, v, w = desc_element.normal
                    X.append(x)
                    Y.append(y)
                    Z.append(z)
                    U.append(u*normal_scale)
                    V.append(v*normal_scale)
                    W.append(w*normal_scale)
            ax.quiver(X, Y, Z, U, V, W)  # quiver
        
        # Set plot general properties    
        ax.set(xlim=xlim, ylim=ylim, zlim=zlim,
               xlabel='X', ylabel='Y', zlabel='Z')
        plt.title(title)
        plt.show()
        
        if current_distribution:
            # Plot problem geometry with current as weight
            X = []
            Y = []
            Z = []
            for slno, element in enumerate(self.discrete_elements):
                loc = element.loc
                X.append(loc[0])
                Y.append(loc[1])
                Z.append(loc[2])
            scat_plot = ax.scatter(X, Y, Z, c=self.I, s=5, cmap='viridis')
            cbar = plt.colorbar(scat_plot, pad=0.1)
            # cbar.set_label('Amps', loc='bottom')
        else:
            # Plot problem geometry as lines
            styler = plot_cycler()
            for subnet, style in zip(self.elements, styler):
                for element in subnet:
                    if isinstance(element, NetworkElementStrip) \
                       or isinstance(element, NetworkElementPipe):
                        start = element.loc
                        end = element.loc_end
                        X = [start[0], end[0]]
                        Y = [start[1], end[1]]
                        Z = [start[2], end[2]]
                        ax.plot(X, Y, Z, **style, linewidth=eplot_linewidth)  # plot line
                    if isinstance(element, NetworkElementPlate):
                        c1 = element.loc - element.w_cap*element.w/2 \
                             - element.h_cap*element.h/2
                        c2 = c1 + element.w_cap * element.w
                        c3 = c2 + element.h_cap * element.h
                        c4 = c3 - element.w_cap * element.w
                        X = [c1[0], c2[0], c3[0], c4[0], c1[0]]
                        Y = [c1[1], c2[1], c3[1], c4[1], c1[1]]
                        Z = [c1[2], c2[2], c3[2], c4[2], c1[2]]
                        ax.plot(X, Y, Z, **style, linewidth=eplot_linewidth)  # plot line
        
        
