from datetime import date

def has_started() -> bool:
    """
    Returns True if this year's season has started
    
    Returns False if this year's season has not started
    """
    today = date.today()
    season_start = date(today.year, 10, 1)
    year_end = date(today.year, 12, 31)
    return season_start <= today <= year_end

def get_seasons() -> dict[str, tuple[date, date]]:
    """Gets all the seasons this app has access to

    {
        "start year-end year": (start date, end date)
    }
    """
    date_ranges = {}

    end_year = (date.today().year + 1 if has_started() else date.today().year)

    for year in range(end_year, 2024, -1):
        start_date = date(year-1, 10, 1)
        end_date = date(year, 4, 30)
        date_ranges[f'{start_date.year}-{end_date.year}'] = (start_date, end_date)
    
    return date_ranges

def current_season():
    return next(iter(seasons))

seasons = get_seasons()