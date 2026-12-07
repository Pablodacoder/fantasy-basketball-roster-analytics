from django import template
from ..utils.seasons import seasons

register = template.Library()

@register.inclusion_tag("partials/season_select.html")
def season_select():
    vals = seasons.keys()
    return {"seasons": vals}