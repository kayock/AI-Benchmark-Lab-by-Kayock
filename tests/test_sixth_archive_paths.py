import pytest
from scripts.package_release import validate_archive_names

@pytest.mark.parametrize('name',[
    'lab/../bad.py','lab//bad.py','/lab/bad.py','lab/a\\b.py',
    'lab/CON.py','lab/LPT1.py','lab/a:stream.py','lab/a./b.py',
    'lab/a /b.py','lab/bad\n.py','lab/COM¹.py',
])
def test_unsafe_archive_path(name):
    with pytest.raises(RuntimeError,match='Unsafe'):
        validate_archive_names([name])

@pytest.mark.parametrize('names',[
    ['lab/A.py','lab/a.py'],
    ['lab/A/x.py','lab/a/y.py'],
    ['lab/x.py','lab/x.py/y.py'],
    ['lab/café.py','lab/cafe\u0301.py'],
    ['lab/a.py','lab/a.py'],
])
def test_archive_collisions(names):
    with pytest.raises(RuntimeError,match='Colliding'):
        validate_archive_names(names)

def test_safe_archive_paths():
    validate_archive_names(['VERSION','lab/a.py','lab/b.py','static/index.html'])
