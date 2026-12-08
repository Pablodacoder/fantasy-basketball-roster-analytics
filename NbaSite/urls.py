"""
URL configuration for NbaSite project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from league import views
# from league.scoring import scoring_view   # Scoring page turned off for now
from league.my_roster import my_roster
from league.league_page import league_page
from league.saved_rosters import saved_rosters_page

urlpatterns = [
    path('', views.home, name='home'),
    path('roster_select', views.roster_select, name='roster_select'),
    path('roster/<int:r_id>', views.roster, name='roster'),
    path('update', views.update_player, name='update'),
    path('refresh_list', views.refresh_list, name='refresh_list'),

    path('trade', views.trade, name='trade'),
    path('search', views.search, name='search'),
    path('refresh_search', views.refresh_search, name='refresh_search'),
    path('search/<int:p_id>', views.player_details, name='player_details'),
    # path('scoring', scoring_view, name='scoring'),   # Scoring page turned off for now
    path('my-roster', my_roster, name='my_roster'),
    path('league', league_page, name='league'),
    path('rosters', saved_rosters_page, name='saved_rosters'),

    path('accounts/', include('accounts.urls')),
    path('admin/', admin.site.urls),
]