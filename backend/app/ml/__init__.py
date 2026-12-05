"""Machine learning and statistical models.

Every model here follows the same rules:

- It refuses to run when there is too little data, and says how much more is needed.
- It is tested against a simple baseline. If it does not beat the baseline, the
  baseline is used and the result says so.
- It reports how reliable it is, in plain words.
- It never changes a category the user set themselves.

Statistics (medians, regressions, interval checks) live alongside the ML models,
but every result names its method so the two are never confused.
"""
