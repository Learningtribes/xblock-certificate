"""Python 3.13 compatibility and unbound-variable regression tests for icxblock."""

import unittest
import warnings
from unittest import mock

from web_fragments.fragment import Fragment
from xblock.field_data import DictFieldData
from xblock.fields import ScopeIds

from icxblock import icxblock as icxblock_module


def _make_block(runtime=None, field_values=None):
    if runtime is None:
        runtime = mock.Mock(spec=[])
    return icxblock_module.CertificateXBlock(
        runtime,
        DictFieldData(field_values or {}),
        ScopeIds('user', 'icxblock', 'def', 'block'),
    )


class TestIcxblockPy313(unittest.TestCase):
    """Verify native Python 3.13 APIs and get_grades_summary edge cases."""

    def test_get_grades_summary_no_course_no_unbound_local_error(self):
        block = _make_block(runtime=mock.Mock(spec=[]))
        self.assertEqual(block.get_grades_summary(), (None, None, None))

    def test_get_grades_summary_exception_no_unbound_local_error(self):
        runtime = mock.Mock()
        runtime.course_id = 'course-v1:org+course+run'
        runtime.modulestore.get_course.side_effect = RuntimeError('modulestore unavailable')
        block = _make_block(runtime=runtime)
        self.assertEqual(block.get_grades_summary(), (None, None, None))

    def test_html_args_handles_missing_student_and_course(self):
        block = _make_block(runtime=mock.Mock(spec=[]))
        self.assertEqual(block.html_args(), (None, False, 0))

    def test_resource_string_and_get_html_render_without_pkg_resources(self):
        block = _make_block(runtime=mock.Mock(spec=[]))
        css = block.resource_string('static/css/icxblock.css')
        self.assertIsInstance(css, str)
        self.assertGreater(len(css.strip()), 0)

        rendered = icxblock_module.get_html(
            'static/html/icxblock.html',
            {
                '_': lambda text: text,
                'success': False,
                'title': 'Midterm Certificate',
                'type': 'Homework',
                'score': 50,
                'pdf': None,
                'staff': False,
            },
        )
        self.assertIsInstance(rendered, str)
        self.assertIn('Midterm Certificate is not available.', rendered)

    def test_student_and_author_view_use_web_fragments_and_i18n_service(self):
        i18n_service = mock.Mock()
        i18n_service.gettext.side_effect = lambda text: f'TR:{text}'
        runtime = mock.Mock()
        runtime.user_is_staff = True
        runtime.service.side_effect = lambda block, name: i18n_service if name == 'i18n' else None

        block = _make_block(runtime=runtime, field_values={'title': 'Cert', 'assignment_type': 'Exam'})
        with mock.patch.object(block, 'html_args', return_value=(None, False, 0)):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                student_frag = block.student_view()
                author_frag = block.author_view()

        self.assertIsInstance(student_frag, Fragment)
        self.assertIsInstance(author_frag, Fragment)
        self.assertIn('TR:Intermediate Certificate', student_frag.content)
        self.assertIn('TR:Preview Certificate', author_frag.content)
        self.assertGreater(i18n_service.gettext.call_count, 0)
        xblock_frag_deprecations = [
            w for w in caught
            if issubclass(w.category, DeprecationWarning) and 'xblock.fragment' in str(w.message)
        ]
        self.assertEqual(xblock_frag_deprecations, [])

    def test_studio_view_renders_edit_template(self):
        runtime = mock.Mock(spec=[])
        block = _make_block(runtime=runtime, field_values={'title': 'My Cert'})
        frag = block.studio_view()
        self.assertIsInstance(frag, Fragment)
        self.assertIn('id="settings-tab"', frag.content)
        self.assertIn('value="My Cert"', frag.content)
