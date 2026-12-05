from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import DeleteAccountForm, SignUpForm


def signup(request):
    """Create an account, log the user in, and send them to the home page."""
    if request.user.is_authenticated:
        return redirect("home")  # already logged in, no need to sign up

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="accounts.backends.EmailBackend")
            return redirect("home")
    else:
        form = SignUpForm()

    return render(request, "accounts/signup.html", {"form": form})


@login_required
def account(request):
    """The account page: who you're logged in as, plus reset and delete links."""
    return render(request, "accounts/account.html")


@login_required
def delete_account(request):
    """Delete the account after the user types their password (S9.5)."""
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