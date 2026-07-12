import re
with open('src/app/components/pages/KGExplorer.tsx', 'r', encoding='utf-8') as f:
    c = f.read()

old = "        toast.success('已定位到「" + "${match.name}" + "」');"
new = "        toast.success('已定位到「' + match.name + '」');"
c = c.replace(old, new)

# Add filter check after setSearchParams
old2 = """        setSearchParams({ node: match.id }, { replace: true });
        toast.success"""
new2 = """        setSearchParams({ node: match.id }, { replace: true });
        if (match.type && !filterTypes.has(match.type)) {
          setFilterTypes(new Set([...Array.from(filterTypes), match.type]));
        }
        toast.success"""
c = c.replace(old2, new2)

with open('src/app/components/pages/KGExplorer.tsx', 'w', encoding='utf-8') as f:
    f.write(c)
print('Done')
