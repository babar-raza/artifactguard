# Utility functions with violations


def format_string(s):  # Bad formatting
    return s.strip().lower()


def validate_email(email):  # Missing docstring
    import re

    pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    return bool(re.match(pattern, email))


class DataProcessor:
    def __init__(self, data):  # Missing docstring + formatting
        self.data = data

    def process(self):
        return [x * 2 for x in self.data]
