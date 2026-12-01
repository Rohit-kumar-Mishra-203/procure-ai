from pathlib import Path

path = Path(".env")
print(f".env found: {path.resolve()}" if path.exists() else ".env NOT FOUND here")

for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    key, _, value = line.partition("=")
    # show the key and only the first 18 characters of the value up to '://'
    head = value.split("://")[0] + "://" if "://" in value else value[:4] + "..."
    print(f"line {n}: key={key!r} value_starts={head!r}")