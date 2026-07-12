import re
with open('src/app/components/pages/SearchPage.tsx', 'r', encoding='utf-8') as f:
    c = f.read()

# Fix double backticks (`` -> `)
c = c.replace('``', '`')

# Remove leading backtick on lines
c = re.sub(r'^`', '', c, flags=re.MULTILINE)

# Fix template literals that lost their content
# Pattern: translate(${  needs backtick before
c = re.sub(r'(node\.attr\("transform", \(d: any\) => )`?translate', r'\1`translate', c)

with open('src/app/components/pages/SearchPage.tsx', 'w', encoding='utf-8') as f:
    f.write(c)
print('Fixed')
