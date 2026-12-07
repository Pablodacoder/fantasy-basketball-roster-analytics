from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from league.context import get_context, save_context
from league.saved_rosters import SESSION_KEY, create_roster

from .forms import DeleteAccountForm, SignUpForm


def signup(request):
    """Create an account, log the user in, and send them to the home page.

    Whatever the guest built before signing up (roster, other managers, taken
    players) becomes the new account's first saved roster.
    """
    if request.user.is_authenticated:
        return redirect("home")  # already logged in, no need to sign up

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            guest = get_context(request)   # read it before logging in, while it's still the guest cookie
            user = form.save()
            login(request, user, backend="accounts.backends.EmailBackend")

            roster = create_roster(user, "My Roster", guest)
            request.session[SESSION_KEY] = roster.id   # start out editing it

            # Saving with _roster_id set clears the roster out of the cookie,
            # but keeps the guest's scoring and window settings.
            guest["_roster_id"] = roster.id
            return save_context(redirect("home"), guest)
    else:
        form = SignUpForm()

    return render(request, "accounts/signup.html", {"form": form})


@login_required
def account(request):
    """The account page: who you're logged in as, plus reset and delete links."""
    return render(request, "accounts/account.html")


@login_required
def delete_account(request):
    """Delete the account after the user types their password."""
    if request.method == "POST":
        form = DeleteAccountForm(request.user, request.POST)
        if form.is_valid():
            user = request.user
            logout(request)   # end the session first
            user.delete()     # rosters and scoring profiles go with it
            return render(request, "accounts/deleted.html")
    else:
        form = DeleteAccountForm(request.user)

    return render(request, "accounts/delete.html", {"form": form})