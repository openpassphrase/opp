import os

from setuptools import setup, find_packages


def read_requirements(filename='requirements.txt'):
    """Return the requirement specifiers listed in a requirements file,
    ignoring blank lines, comment lines and trailing comments."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    with open(path) as f:
        lines = (line.split('#', 1)[0].strip() for line in f)
        return [line for line in lines if line]


setup(
    name='openpassphrase',
    version='1.1.0',
    include_package_data=True,
    packages=find_packages(),
    install_requires=read_requirements(),
    zip_safe=False,
    entry_points={
        'console_scripts': [
            'opp-db=opp.tools.dbmgr:main',
        ],
    },
)
