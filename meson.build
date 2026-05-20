project('scsdiffpy', 'c',
  version : '0.1.0',
  license: 'MIT',
  meson_version: '>=0.64.0',
)

py_mod = import('python')
py = py_mod.find_installation()
py_dep = py.dependency()

py.install_sources(
  'scsdiffpy/classes.py',
  'scsdiffpy/calc.py',
  'scsdiffpy/gui.py',
  'scsdiffpy/download.py',
  'scsdiffpy/io.py',
  'scsdiffpy/process.py',
  'scsdiffpy/project.py',
  'scsdiffpy/thread.py',
  'scsdiffpy/__init__.py',
  'scsdiffpy/scripts/scsdiff_auto.py',
  'scsdiffpy/scripts/scsdiff_manual.py',
  'scsdiffpy/scripts/scsdiff_filter.py',
  'scsdiffpy/scripts/scsdiff_export.py',
  'scsdiffpy/scripts/__init__.py',
  pure: false,
  preserve_path: true,
)
