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


def _make_student(name='Ada Lovelace', is_staff=False):
    student = mock.Mock()
    student.profile.name = name
    student.is_staff = is_staff
    return student


def _grades_summary(assignment_type='Homework', percent=0.6):
    return {
        'grade_breakdown': {
            assignment_type: {
                'detail': '%s = %.2f%% of a possible 100.00%%' % (assignment_type, percent * 100),
                'percent': percent,
            },
        },
    }


class _GradeFactoryPatch:
    """Patch CourseGradeFactory so ``html_args`` can run without a real course."""

    def __init__(self, summary):
        self.summary = summary

    def __enter__(self):
        self._patcher = mock.patch.object(
            icxblock_module, 'CourseGradeFactory',
            return_value=mock.Mock(read=mock.Mock(return_value=mock.Mock(summary=self.summary))),
        )
        self._patcher.start()
        return self

    def __exit__(self, *exc_info):
        self._patcher.stop()
        return False


class TestCertificateTemplateSafety(unittest.TestCase):
    """Author-supplied ``html_template`` must be data, never executed code."""

    def _render(self, template, issue_date='12/25/2026', threshold=0):
        # A non-empty issue_date keeps the render on the certificate path; an empty one
        # derives the date from StudentModule rows, which needs a real course.
        block = _make_block(
            field_values={
                'html_template': template,
                'title': 'Cert',
                'assignment_type': 'Homework',
                'issue_date': issue_date,
                'success_threshold': threshold,
            },
        )
        student = _make_student()
        course = mock.Mock()
        with _GradeFactoryPatch(_grades_summary()):
            return block.html_args(student=student, course=course)

    def test_python_expression_in_template_is_not_executed(self):
        payload = "${__import__('os').popen('id').read()}"
        html, success, _percentage = self._render(payload)

        self.assertTrue(success)
        # The placeholder is not in the allowed set, so it stays literal.
        self.assertIn(payload, html)
        self.assertNotIn('uid=', html)

    def test_mako_control_block_is_not_executed(self):
        payload = '<% import os %>${7*7}'
        html, _success, _percentage = self._render(payload)

        self.assertIn('<% import os %>', html)
        self.assertIn('${7*7}', html)
        self.assertNotIn('49', html)

    def test_known_placeholders_are_substituted_and_html_escaped(self):
        block = _make_block(
            field_values={
                'html_template': 'Date=${issue_date} Name=${full_name} Type=${assignment_type}',
                'title': 'Cert',
                'assignment_type': 'Homework',
                'issue_date': '12/25/2026',
                'success_threshold': 0,
            },
        )
        student = _make_student(name='<script>alert(1)</script>')
        course = mock.Mock()
        with _GradeFactoryPatch(_grades_summary()):
            html, success, _percentage = block.html_args(student=student, course=course)

        self.assertTrue(success)
        self.assertIn('Type=Homework', html)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
        self.assertNotIn('<script>alert(1)</script>', html)

    def test_unknown_placeholder_is_left_visible_instead_of_blanked(self):
        html, _success, _percentage = self._render('Missing=${not_a_real_name}')

        self.assertIn('${not_a_real_name}', html)

    def test_none_template_renders_empty_instead_of_raising(self):
        """`studio_submit` stores whatever the form posted, so the field can hold None."""
        html, success, _percentage = self._render(None)

        self.assertTrue(success)
        self.assertEqual(html, '')

    def test_staff_preview_path_does_not_execute_template_code(self):
        block = _make_block(
            field_values={
                'html_template': "${__import__('os').popen('id').read()}",
                'title': 'Cert',
                'assignment_type': 'Homework',
            },
        )
        student = _make_student(is_staff=True)
        # No grade breakdown -> success stays False, which is the staff preview path.
        with _GradeFactoryPatch({}):
            html, success, _percentage = block.html_args(student=student, course=mock.Mock())

        self.assertFalse(success)
        self.assertNotIn('uid=', html)


class TestIssueDateParsing(unittest.TestCase):
    """Stored dates appear in several layouts; none of them may raise."""

    def test_recognised_formats_parse(self):
        cases = {
            '12/25/2026': (2026, 12, 25),
            '25/12/2026': (2026, 12, 25),
            '12-25-2026': (2026, 12, 25),
            '2026/12/25': (2026, 12, 25),
        }
        for raw, expected in cases.items():
            with self.subTest(issue_date=raw):
                parsed = icxblock_module.parse_issue_date(raw)
                self.assertIsNotNone(parsed, raw)
                self.assertEqual((parsed.year, parsed.month, parsed.day), expected)

    def test_iso_date_parses(self):
        parsed = icxblock_module.parse_issue_date('2026-12-25')
        self.assertEqual((parsed.year, parsed.month, parsed.day), (2026, 12, 25))

    def test_single_digit_components_parse(self):
        """A one-digit month or day must not corrupt the inferred format string."""
        cases = {
            '1/2/2026': (2026, 1, 2),
            '01/02/2026': (2026, 1, 2),
            '2026/1/2': (2026, 1, 2),
            '2026-1-2': (2026, 1, 2),
            '3/4/2026': (2026, 3, 4),
        }
        for raw, expected in cases.items():
            with self.subTest(issue_date=raw):
                parsed = icxblock_module.parse_issue_date(raw)
                self.assertIsNotNone(parsed, raw)
                self.assertEqual((parsed.year, parsed.month, parsed.day), expected)

    def test_out_of_range_values_return_none_instead_of_raising(self):
        for raw in ('13/13/2026', '2026/12/25/1', '31/31/2026'):
            with self.subTest(issue_date=raw):
                self.assertIsNone(icxblock_module.parse_issue_date(raw))

    def test_unparseable_and_empty_values_return_none(self):
        for raw in ('', None, 'not a date', '1'):
            with self.subTest(issue_date=raw):
                self.assertIsNone(icxblock_module.parse_issue_date(raw))

    def test_unparseable_date_does_not_break_rendering(self):
        block = _make_block(
            field_values={
                'html_template': 'Date=${issue_date};',
                'title': 'Cert',
                'assignment_type': 'Homework',
                'issue_date': 'not a date',
                'success_threshold': 0,
            },
        )
        with _GradeFactoryPatch(_grades_summary()):
            html, success, _percentage = block.html_args(
                student=_make_student(), course=mock.Mock(),
            )

        self.assertTrue(success)
        self.assertIn('Date=;', html)

    def test_iso_issue_date_renders_without_raising(self):
        block = _make_block(
            field_values={
                'html_template': 'Date=${issue_date};',
                'title': 'Cert',
                'assignment_type': 'Homework',
                'issue_date': '2026-12-25',
                'success_threshold': 0,
            },
        )
        with _GradeFactoryPatch(_grades_summary()):
            html, success, _percentage = block.html_args(
                student=_make_student(), course=mock.Mock(),
            )

        self.assertTrue(success)
        self.assertNotIn('Date=;', html)
