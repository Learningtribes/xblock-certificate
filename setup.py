"""Setup for icxblock XBlock."""

import os
from setuptools import setup


def package_data(pkg, roots):
    """Generic function to find package_data.

    All of the files under each of the `roots` will be declared as package
    data for package `pkg`.

    """
    data = []
    for root in roots:
        for dirname, _, files in os.walk(os.path.join(pkg, root)):
            for fname in files:
                data.append(os.path.relpath(os.path.join(dirname, fname), pkg))

    return {pkg: data}


setup(
    name='icxblock-xblock',
    version='0.2',
    description='icxblock XBlock',   # TODO: write a better description.
    license='UNKNOWN',          # TODO: choose a license: 'AGPL v3' and 'Apache 2.0' are popular.
    packages=[
        'icxblock',
    ],
    # The three packages used to be pinned exactly, to `XBlock==1.2.9`, `lxml==3.8.0` and
    # `web-fragments==0.2.2`. Those pins are what stop this XBlock installing on Python 3.13:
    # lxml 3.8.0 has no wheel for it and does not build from source, and web-fragments 0.2.2 is a
    # Python 2 era release. `pip install -e .` would also try to *downgrade* a platform venv that
    # already has newer versions, breaking the whole platform.
    #
    # The pins were never load-bearing here. The block imports neither lxml nor web-fragments
    # directly — grep for both in icxblock/icxblock.py returns nothing — and the only XBlock API it
    # touches (`XBlock`, `xblock.fields.Scope/String/Integer/Dict`, `xblock.fragment.Fragment` with
    # `add_css` / `add_javascript` / `initialize_js`, `XBlock.needs`, `XBlock.json_handler`,
    # `XBlock.ugettext`) is unchanged in 6.x. `XBlock` itself already declares both of the other two
    # as dependencies, unpinned, so keeping them listed here only records "this needs them present".
    #
    # The ranges are bounded on both ends. The lower bounds are the versions this block has actually
    # run against (the 2.7 line, and production before it). Each upper bound is the next major above
    # what was verified here — XBlock 6.1.0, lxml 5.3.2, web-fragments 4.0.0 — so a future major that
    # removes an API fails at install time instead of at render time. The lxml bound is `<6` rather
    # than `<7` on purpose: 5.3.2 is what was exercised, and 6.x is a different major that this block
    # has never been rendered against.
    #
    # On precedence: the platform pins these exactly in `requirements/py313-internal/runtime-public.in`,
    # so what is listed here never decides which version gets installed; it only has to be satisfiable
    # by what the platform provides. Every other XBlock on the same image states a lower bound and no
    # upper bound (`ilt-xblock`, `iframe-id-xblock` and `xblock-pdf` all say `XBlock>=1.2.9` with a
    # bare `lxml`); the upper bounds below are a deliberate tightening of that house pattern, not a
    # departure from it.
    #
    # Verified by installing against the platform's py313 pins and importing the module, reading its
    # packaged templates and CSS with pkg_resources, rendering `static/html/icxblock.html` through
    # Mako, and rendering `static/html/icxblock_edit.html` through `django.template` with a `Context`.
    install_requires=[
        'XBlock>=1.2.9,<7',
        'lxml>=3.8.0,<6',
        'web-fragments>=0.2.2,<5',
    ],
    entry_points={
        'xblock.v1': [
            'icxblock = icxblock:CertificateXBlock',
        ]
    },
    package_data=package_data("icxblock", ["static", "public"]),
)
