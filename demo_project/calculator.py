# Sample file with intentional violations for AutoFix demo

import os
import sys
import json
import unused_import  # SEV-2: Unused import

def   add_numbers(a,b):  # SEV-1: Formatting issues
        return a+b

def subtract(x,y):  # Missing docstring (SEV-3)
    return x - y

class Calculator:  # Missing class docstring
    def multiply(self, a, b):  # Missing method docstring
        return a*b

    def divide(self,a,b):  # Bad formatting + missing docstring
        if b==0:
            return None
        return a/b

def process_data(data):  # Missing docstring
    result = []
    for item in data:
        if item > 0:
            result.append(item * 2)
    return result

# Potential secret (SEV-5)
API_KEY = "sk-1234567890abcdef"
DATABASE_URL = "postgresql://user:password123@localhost/db"
