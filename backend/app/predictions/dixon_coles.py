"""Dixon-Coles model: the Poisson model plus a correction for low scores.

It learns the same strengths as PoissonModel and one more number, rho, all at the same
time. See low_scores.py for the correction itself.
"""

from app.predictions.poisson import PoissonModel


class DixonColesModel(PoissonModel):
    name = "dixon-coles"
    corrects_low_scores = True
