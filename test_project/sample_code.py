"""Sample code with intentional violations for testing auto-fix system."""
import sys
import os
import json
from pathlib import Path

def    badly_formatted_function(   x,y,z   ):
    """This function has formatting issues."""
    result=x+y+z
    if result>10:
        return    result
    else:
        return result*2

class   BadlyFormattedClass:
    def __init__(self,name,value):
        self.name=name
        self.value=value

    def   get_data(self):
        return {"name":self.name,"value":self.value}

def function_missing_docstring(a, b):
    return a * b + 1

def another_function_no_docstring():
    x = 10
    y = 20
    return x + y

# Unused import: json is not used
# Wrong import order: sys, os should be together, pathlib separate
