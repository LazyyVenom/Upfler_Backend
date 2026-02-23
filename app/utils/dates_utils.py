from datetime import datetime, timedelta


def default_start_time():
    return datetime.now() - timedelta(days=5)


def default_end_time():
    return datetime.now()
