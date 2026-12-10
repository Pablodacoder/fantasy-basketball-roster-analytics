from django.shortcuts import get_object_or_404
from nba.models import Player, BoxScore

import numpy as np
import pandas as pd

from sklearn.linear_model import LinearRegression

def predict_score(box_score_df, stats):
    """ Predicts how a player will perform given their box scores using Linear Regression

    Does not know or care about the date of the next game.
    
    Returns dictionary of every category passed in as stats.
    """
    model = LinearRegression()
    x = box_score_df.index.to_numpy().reshape(-1, 1)
    
    predictions = {}
    for stat in stats:
        y = box_score_df[stat]
        model.fit(x, y)
        
        next = len(x) + 1
        prediction = model.predict([[next]])
        
        # Ensures the prediction does not go below 0
        predictions[stat] = np.max([prediction[0], 0]).round(2)
    
    return predictions