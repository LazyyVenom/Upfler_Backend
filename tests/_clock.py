from app.utils.dates import local_today


def utc_today():
    return local_today("UTC")
