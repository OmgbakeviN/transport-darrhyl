from django.contrib.auth.decorators import user_passes_test

ROLE_PASSENGER = "PASSENGER"
ROLE_CONTROLLER = "CONTROLLER"
ROLE_ADMIN = "ADMIN"


def has_role(user, *role_names: str):
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    # Un ADMIN applicatif peut accéder à tout ce qui est protégé par group_required
    if user.groups.filter(name=ROLE_ADMIN).exists():
        return True

    return user.groups.filter(name__in=role_names).exists()


def group_required(*role_names: str):
    return user_passes_test(lambda user: has_role(user, *role_names))