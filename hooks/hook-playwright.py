"""Keep Playwright's driver-relative Python package on the filesystem.

Playwright computes its bundled Node executable and CLI paths relative to
inspect.getfile(playwright). PyInstaller's default PYZ collection hides those
files inside the archive, which breaks that path lookup in a frozen build.
"""
module_collection_mode = "py"
