"""Datacenter Engineering Calculator.

Pure calculation core lives in :mod:`dccalc.core`; the Tkinter GUI in
:mod:`dccalc.gui`.  Every calculation returns a :class:`dccalc.core.report.Result`
that records the formula, the substituted numbers and the result for every step,
so the "calculation base" can be shown, exported and checked.
"""

__version__ = "0.10.0"
