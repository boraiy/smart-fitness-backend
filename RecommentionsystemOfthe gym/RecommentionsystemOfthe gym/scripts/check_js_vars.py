import re

with open('frontend/js/app.js', 'r', encoding='utf-8') as f:
    js_content = f.read()

with open('frontend/index.html', 'r', encoding='utf-8') as f:
    html_content = f.read()

# Find all id attributes in HTML
html_ids = re.findall(r'id=["\']([^"\']+)["\']', html_content)

# Find all declared variables in JS
declarations = set(re.findall(r'(?:const|let|var)\s+([a-zA-Z0-9_$]+)', js_content))

# Look for direct references in JS like: someId.innerHTML, someId.addEventListener, etc.
property_accesses = set(re.findall(r'\b([a-zA-Z0-9_$]+)\.(?:innerHTML|style|addEventListener|value|disabled|classList|textContent|appendChild|querySelectorAll|querySelector)\b', js_content))

# Standard browser globals
browser_globals = {
    'window', 'document', 'console', 'Math', 'JSON', 'e', 'target', 'parent', 'btn', 'el', 'toast', 'container', 'res', 'response', 'div', 'ul', 'radio', 'inputEl', 'errEl', 's', 'b', 'd', 'k', 'v', 'ex', 'day', 'plan', 'adapt', 'submitBtn', 'closeBtn', 'macroCards', 'altCard'
}

undeclared = []
for var in property_accesses:
    if var not in declarations and var not in browser_globals:
        undeclared.append(var)

print("Undeclared property accesses in app.js:", undeclared)
