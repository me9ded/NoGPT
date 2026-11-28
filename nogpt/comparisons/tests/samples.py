"""Sample programs used across the comparison tests."""

BINARY_SEARCH = '''def binary_search(items, target):
    """Return the index of target in sorted items, or -1."""
    low, high = 0, len(items) - 1
    while low <= high:
        mid = (low + high) // 2
        if items[mid] == target:
            return mid
        elif items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1


def main():
    data = [1, 3, 5, 7, 9, 11]
    print(binary_search(data, 7))
'''

# Same program: different spacing, line breaks and comments.
BINARY_SEARCH_REFORMATTED = '''def binary_search( items,target ):
    low,high = 0,len(items)-1   # search bounds
    while low<=high:
        mid=(low+high)//2
        if items[mid]==target: return mid
        elif items[mid]<target: low=mid+1
        else: high=mid-1
    return -1
def main():
    # entry point
    data=[1,3,5,7,9,11]
    print(binary_search(data,7))
'''

# Same logic, every identifier and literal changed.
BINARY_SEARCH_RENAMED = '''def find(arr, x):
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        m = (lo + hi) // 2
        if arr[m] == x:
            return m
        elif arr[m] < x:
            lo = m + 1
        else:
            hi = m - 1
    return -1


def run():
    values = [2, 4, 6, 8]
    print(find(values, 6))
'''

# Same algorithm, different implementation strategy (recursion).
BINARY_SEARCH_RECURSIVE = '''def binary_search(items, target, low=0, high=None):
    if high is None:
        high = len(items) - 1
    if low > high:
        return -1
    mid = (low + high) // 2
    if items[mid] == target:
        return mid
    if items[mid] < target:
        return binary_search(items, target, mid + 1, high)
    return binary_search(items, target, low, mid - 1)


def main():
    data = [1, 3, 5, 7, 9, 11]
    print(binary_search(data, 7))
'''

# Unrelated program.
WORD_STATS = '''import csv
from collections import Counter


class WordStats:
    def __init__(self, path):
        self.path = path
        self.counts = Counter()

    def load(self):
        with open(self.path, newline="") as fh:
            for row in csv.reader(fh):
                for cell in row:
                    self.counts.update(cell.lower().split())
        return self

    def top(self, n=5):
        return [word for word, _ in self.counts.most_common(n)]
'''

JS_ADD = """function add(a, b) {
  // add two numbers
  return a + b;
}
for (let i = 0; i < 10; i++) {
  console.log(add(i, i * 2));
}
"""

JS_ADD_RENAMED = """function sum(x,y){return x+y;}
for(let k=0;k<5;k++){console.log(sum(k,k*3));}
"""
