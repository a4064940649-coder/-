#!/usr/bin/env python3
"""Strip HTML to plain text (for reading law pages). Usage: python3 -I -B html2text.py <file> [start_marker]"""
import sys, re, html
t = open(sys.argv[1], encoding='utf-8', errors='replace').read()
s = re.sub(r'<script.*?</script>|<style.*?</style>', '', t, flags=re.S)
s = html.unescape(re.sub(r'<[^>]+>', '\n', s))
s = re.sub(r'[ \t\r]+', ' ', s)
s = re.sub(r'\n\s*\n+', '\n', s)
if len(sys.argv) > 2:
    i = s.find(sys.argv[2]); s = s[i:] if i >= 0 else s
print(s)
